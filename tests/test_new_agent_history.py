import unittest
from unittest.mock import Mock, patch
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import tool

from langchain_core.messages import AIMessage

from resolvepilot.new_agent.agent_graph import AgentGraph
from resolvepilot.new_agent.agent_settings import AgentSettings
from resolvepilot.new_agent.session import AgentSession
from resolvepilot.new_agent.llm_service import LLMService


class SessionTests(unittest.TestCase):
    def setUp(self):
        with patch("resolvepilot.new_agent.llm_service.ChatOllama"):
            self.llm = LLMService(AgentSettings())
        self.model = Mock()
        self.llm.model.invoke = self.model.invoke
        self.llm.model.bind_tools.return_value = RunnableLambda(
            lambda prompt: self.model.invoke(prompt.to_messages())
        )
        self.agent = AgentGraph(self.llm, [])
        self.history = Mock()
        self.history.recent.return_value = [("Hello", "Hi")]
        self.session = AgentSession(self.agent, self.history, "customer", "ticket")

    def test_prompt_history_and_final_reply(self):
        self.model.invoke.return_value = AIMessage("<think>internal</think>Welcome!")
        self.assertEqual(self.session.send("Next"), "Welcome!")
        self.history.recent.assert_called_once_with("customer", "ticket", 3)
        messages = self.model.invoke.call_args.args[0]
        self.assertEqual([m.type for m in messages], ["system", "human", "ai", "human"])
        self.assertEqual([m.text for m in messages], [self.agent.settings.system_prompt_path.read_text().strip() + "\n/no_think", "Hello", "Hi", "Next"])
        self.history.save.assert_called_once_with("customer", "ticket", "Next", "Welcome!", order_id=None)
        self.assertEqual([m.text for m in self.session.current_state["history"]],
                         ["Hello", "Hi", "Next", "Welcome!"])

    def test_history_is_bounded_and_not_duplicated(self):
        turns = [("a", "1"), ("b", "2"), ("c", "3")]
        self.history.recent.side_effect = [turns, turns[1:] + [("d", "4")]]
        self.model.invoke.side_effect = [AIMessage("4"), AIMessage("5")]
        self.session.send("d")
        self.session.send("e")
        messages = self.model.invoke.call_args.args[0]
        self.assertEqual([m.text for m in messages[1:]], ["b", "2", "c", "3", "d", "4", "e"])
        self.assertEqual([m.text for m in self.session.current_state["history"]],
                         ["c", "3", "d", "4", "e", "5"])
        self.assertEqual(self.history.save.call_count, 2)

    def test_failed_write_preserves_previous_state(self):
        self.model.invoke.return_value = AIMessage("OK")
        self.session.send("Saved")
        previous = self.session.current_state
        self.history.save.side_effect = ConnectionError()
        with self.assertRaises(ConnectionError):
            self.session.send("Unsaved")
        self.assertIs(self.session.current_state, previous)

    def test_incomplete_response_is_not_saved(self):
        self.model.invoke.return_value = AIMessage("<think>unfinished")
        with self.assertRaises(ValueError):
            self.session.send("Next")
        self.history.save.assert_not_called()

    def test_tool_loop_keeps_question_and_history_once(self):
        @tool
        def lookup() -> str:
            """Return sample order data."""
            return "delayed"

        self.session.agent = AgentGraph(self.llm, [lookup])
        self.model.invoke.side_effect = [
            AIMessage(content="", tool_calls=[{"id": "test", "name": "lookup", "args": {}}]),
            AIMessage("Your order is delayed."),
        ]
        self.session.send("Where is it?")
        messages = self.model.invoke.call_args.args[0]
        self.assertEqual([m.type for m in messages], ["system", "human", "ai", "human", "ai", "tool"])
        self.assertEqual([m.text for m in messages[1:]], ["Hello", "Hi", "Where is it?", "", "delayed"])
        self.assertEqual(messages[-1].tool_call_id, "test")
        self.history.save.assert_called_once_with("customer", "ticket", "Where is it?", "Your order is delayed.", order_id=None)

    def test_invalid_id_never_looks_up_a_prefix(self):
        reply = self.session.send("my order number is ORD-10011")
        self.assertIn("four digits", reply)
        self.model.invoke.assert_not_called()
        self.assertIsNone(self.session.current_state["order_id"])

    def test_order_id_reaches_tool_runtime(self):
        from resolvepilot.new_agent.tools import build_tools
        from resolvepilot.db.orders import LookupResult, LookupStatus
        orders = Mock()
        orders.lookup.return_value = LookupResult(status=LookupStatus.UNAVAILABLE)
        self.session.agent = AgentGraph(self.llm, build_tools(orders, Mock()))
        self.model.invoke.side_effect = [
            AIMessage(content="", tool_calls=[{"id": "test", "name": "lookup_order", "args": {}}]),
            AIMessage("Please verify the number."),
        ]
        self.session.send("My order is ord-1001.")
        orders.lookup.assert_called_once_with("customer", "ORD-1001")

    def test_long_or_truncated_output_is_not_saved(self):
        for message in (AIMessage("x" * 1001), AIMessage("partial", response_metadata={"done_reason": "length"})):
            self.model.invoke.return_value = message
            self.assertIn("try again", self.session.send("Hello"))
        self.history.save.assert_not_called()

    def test_skip_bad_history_and_remove_generated_examples(self):
        self.history.recent.return_value = [
            ("Check ORD-10011", "Hello Sam, confirm ORD-10011 without the parenthesis."),
            ("My parcel is late.", "Could you share your order number (e.g., **ORD-10011**)?"),
        ]
        self.model.invoke.return_value = AIMessage("Please provide your order number (e.g., ORD-1234).")
        reply = self.session.send("Can you check with my customer ID?")
        self.assertEqual(reply, "Please provide your order number.")
        self.history.save.assert_called_once_with("customer", "ticket", "Can you check with my customer ID?", reply, order_id=None)
        messages = self.model.invoke.call_args.args[0]
        self.assertEqual([m.text for m in messages[1:]], [
            "Check [invalid order number]", "My parcel is late.", "Could you share your order number?", "Can you check with my customer ID?"
        ])

    def test_greeting_does_not_reopen_old_issue_but_followup_has_history(self):
        self.history.recent.return_value = [("My package is late", "Which order?")]
        self.model.invoke.return_value = AIMessage("Welcome!")
        self.session.send("Hi, my name is Sam.")
        messages = self.model.invoke.call_args.args[0]
        self.assertEqual([m.type for m in messages], ["system", "human"])
        self.assertEqual(messages[-1].text, "Hi, my name is Sam.")
        self.history.recent.return_value.append(("Hi, my name is Sam.", "Welcome!"))
        self.session.send("Why do you need my order number?")
        messages = self.model.invoke.call_args.args[0]
        self.assertEqual(messages[1].text, "My package is late")
        self.assertEqual(messages[-1].text, "Why do you need my order number?")

    def test_only_verified_order_reaches_history(self):
        from resolvepilot.db.orders import LookupResult, LookupStatus, OrderFacts
        from resolvepilot.new_agent.tools import build_tools

        orders = Mock()
        facts = OrderFacts(product="Keyboard", delivery_status="delayed",
                           expected_delivery_date="2026-12-08")
        orders.lookup.return_value = LookupResult(status=LookupStatus.FOUND, facts=facts)
        self.session.agent = AgentGraph(self.llm, build_tools(orders, Mock()))
        self.model.invoke.side_effect = [
            AIMessage("", tool_calls=[{"id": "lookup", "name": "lookup_order", "args": {}}]),
            AIMessage("Your keyboard is delayed."),
        ]

        reply = self.session.send("Where is ORD-1001?")

        self.assertEqual(self.session.current_state["order"].facts, facts)
        self.history.save.assert_called_once_with(
            "customer", "ticket", "Where is ORD-1001?", reply, order_id="ORD-1001"
        )
