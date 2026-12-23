"""Opt-in test using local Ollama, seeded PostgreSQL and the real agent."""
import os
import unittest
from contextlib import nullcontext
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from resolvepilot.app.main import app


@unittest.skipUnless(os.getenv("RUN_CHAT_LIVE") == "1", "Requires Ollama and seeded PostgreSQL")
class LiveChatTests(unittest.TestCase):
    def test_customer_ticket_chat_and_tools(self):
        client = self.enterContext(TestClient(app))
        db = app.state.history.db
        conn = self.enterContext(db.connect())
        self.enterContext(patch.object(db, "connect", side_effect=lambda: nullcontext(conn)))
        self.addCleanup(conn.rollback)

        def post(path, body, expected=201):
            response = client.post(path, json=body)
            self.assertEqual(response.status_code, expected, response.text)
            return response.json()

        customer = post("/customers", {"name": "Sam", "email": f"{uuid4()}@example.com"})

        def open_ticket(customer_id):
            ticket = post("/tickets", {"customer_id": customer_id})
            return {"customer_id": customer_id, "ticket_id": ticket["ticket_id"]}

        def send(ticket, message):
            result = post("/chat", {**ticket, "message": message}, 200)
            self.assertEqual(result["ticket_id"], ticket["ticket_id"])
            self.assertTrue(result["reply"].strip())
            return result["reply"]

        ticket = open_ticket(customer["customer_id"])
        post("/chat", {**ticket, "customer_id": "CUS-001", "message": "Hello"}, 404)
        turns = []
        for message in ["Hi, my name is Sam.", "What is my name?"]:
            turns.append((message, send(ticket, message)))
        self.assertIn("sam", turns[-1][1].lower())
        self.assertEqual(app.state.history.recent(**ticket, limit=3), turns)

        demo = open_ticket("CUS-001")
        reply = send(demo, "Please check the delivery status of my order ORD-1001.")
        self.assertIn("keyboard", reply.lower())
        self.assertEqual(app.state.tickets.get(**demo).order_id, "ORD-1001")
        from resolvepilot.rag import PolicyRAG
        search = PolicyRAG.search
        with patch.object(PolicyRAG, "search", autospec=True, side_effect=search) as spy:
            send(demo, "What is your company policy for overdue deliveries? Please check your policies.")
            self.assertTrue(spy.called)
        self.assertEqual(len(app.state.history.recent(**demo, limit=3)), 2)
