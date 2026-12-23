import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from resolvepilot.app.main import app


class ChatApiTests(unittest.TestCase):
    def setUp(self):
        self.agent, self.history = Mock(), Mock()
        self.history.recent.return_value = []
        self.agent.settings.history_limit = 3
        self.agent.settings.max_reply_chars = 1000
        self.enterContext(patch("resolvepilot.app.main.setup_agent", return_value=(self.agent, self.history)))
        self.client = self.enterContext(TestClient(app))
        self.get_ticket = self.enterContext(patch.object(app.state.tickets, "get"))
        self.ids = {"customer_id": "CUS-001", "ticket_id": "ticket"}
        self.ticket = Mock(**self.ids, status="open", order_id="ORD-1001")
        self.get_ticket.return_value = self.ticket
        self.body = {**self.ids, "message": " Next "}

    def test_follow_up(self):
        self.history.recent.return_value = [("Hi", "Hello")]
        self.agent.invoke.side_effect = lambda state: {**state, "messages": [AIMessage("OK")]}
        response = self.client.post("/chat", json=self.body)
        self.assertEqual(response.json(), {"ticket_id": "ticket", "reply": "OK"})
        self.get_ticket.assert_called_once_with("CUS-001", "ticket")
        state = self.agent.invoke.call_args.args[0]
        self.assertEqual(state["order_id"], "ORD-1001")
        self.assertEqual([m.text for m in state["history"]], ["Hi", "Hello"])
        self.history.save.assert_called_once_with("CUS-001", "ticket", "Next", "OK", order_id=None)

    def test_missing_or_closed(self):
        self.ticket.status = "closed"
        self.assertEqual(self.client.post("/chat", json=self.body).status_code, 409)
        self.get_ticket.return_value = None
        self.assertEqual(self.client.post("/chat", json=self.body).status_code, 404)
        self.history.recent.assert_not_called()
        self.agent.invoke.assert_not_called()

    def test_invalid_message(self):
        for message in [" ", "x" * 2001, "a\x00b"]:
            response = self.client.post("/chat", json={**self.ids, "message": message})
            self.assertEqual(response.status_code, 422)
        self.get_ticket.assert_not_called()

    def test_failed_agent(self):
        for error, code in [(ConnectionError("private"), 503), (ValueError("private"), 502)]:
            self.agent.invoke.side_effect = error
            response = self.client.post("/chat", json=self.body)
            self.assertEqual(response.status_code, code)
            self.assertNotIn("private", response.text)
        self.history.save.assert_not_called()

    def test_stream_checks_ticket_before_start(self):
        self.get_ticket.return_value = None
        response = self.client.post("/chat/stream", json=self.body)
        self.assertEqual(response.status_code, 404)
        self.agent.invoke.assert_not_called()

    def test_stream_error_is_private(self):
        self.agent.invoke.side_effect = ConnectionError("private")
        response = self.client.post("/chat/stream", json=self.body)
        self.assertIn("event: error", response.text)
        self.assertNotIn("private", response.text)
        self.assertNotIn("event: final", response.text)
        self.history.save.assert_not_called()

    def test_stream_direct_reply(self):
        self.agent.invoke.side_effect = lambda state, config: {**state, "messages": [AIMessage("Hello")]}
        response = self.client.post("/chat/stream", json=self.body)
        self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
        self.assertIn("analyzing", response.text)
        self.assertNotIn("checking_", response.text)
        self.assertIn("event: final", response.text)
        self.assertIn("Hello", response.text)
        self.history.save.assert_called_once()

    def test_graph_streams_tool_status_without_tool_contents(self):
        from langchain_core.runnables import RunnableLambda
        from resolvepilot.new_agent.agent_graph import AgentGraph
        from resolvepilot.new_agent.agent_settings import AgentSettings
        from resolvepilot.new_agent.tools import build_tools
        from resolvepilot.db.orders import LookupResult, LookupStatus

        orders, rag, llm = Mock(), Mock(), Mock()
        orders.lookup.return_value = LookupResult(status=LookupStatus.UNAVAILABLE)
        rag.search.return_value = []
        llm.settings = AgentSettings()
        answers = iter([
            AIMessage("", tool_calls=[{"id": "1", "name": "lookup_order", "args": {}}]),
            AIMessage("", tool_calls=[{"id": "2", "name": "search_policy", "args": {"query": "private"}}]),
            AIMessage("Final answer"),
        ])
        llm.bind_tools.return_value = RunnableLambda(lambda state: next(answers))
        graph = AgentGraph(llm, build_tools(orders, rag))
        with patch.object(app.state, "agent", graph):
            response = self.client.post("/chat/stream", json=self.body)
        text = response.text
        self.assertLess(text.index("checking_order"), text.index("checking_policy"))
        self.assertLess(text.index("checking_policy"), text.index("event: final"))
        self.assertNotIn("private", text)
        self.assertNotIn("Order unavailable", text)
        self.assertEqual(text.count("Final answer"), 1)
        self.history.save.assert_called_once()

    def test_status_sent_before_agent_returns(self):
        from threading import Event

        sent = Event()

        async def observe(scope, receive, send):
            async def capture(event):
                await send(event)
                if b"analyzing" in event.get("body", b""):
                    sent.set()
            await app(scope, receive, capture)

        def invoke(state, config):
            if not sent.wait(timeout=3):
                raise TimeoutError("Status was buffered")
            return {**state, "messages": [AIMessage("Done")]}

        self.agent.invoke.side_effect = invoke
        response = TestClient(observe).post("/chat/stream", json=self.body)
        self.assertIn("event: final", response.text)
