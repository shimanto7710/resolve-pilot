import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import OperationalError

from resolvepilot.app.main import app
from resolvepilot.db.tickets import Ticket


class TicketApiTests(unittest.TestCase):
    def setUp(self):
        startup = patch("resolvepilot.app.main.setup_agent", return_value=(Mock(), Mock()))
        startup.start()
        self.addCleanup(startup.stop)
        self.client = self.enterContext(TestClient(app))
        self.create = self.enterContext(patch.object(app.state.tickets, "create"))

    def test_create(self):
        now = datetime.now(timezone.utc)
        ticket = Ticket(ticket_id=str(uuid4()), customer_id="CUS-001", order_id=None,
                        status="open", created_at=now, updated_at=now)
        self.create.return_value = ticket
        response = self.client.post("/tickets", json={"customer_id": " CUS-001 "})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), ticket.model_dump(mode="json"))
        self.create.assert_called_once_with("CUS-001")

    def test_unknown_customer(self):
        self.create.return_value = None
        response = self.client.post("/tickets", json={"customer_id": "unknown"})
        self.assertEqual(response.status_code, 404)

    def test_reject_invalid_fields(self):
        for body in [{}, {"customer_id": " "}, {"customer_id": "a\x00b"},
                     {"customer_id": "CUS-001", "status": "closed"},
                     {"customer_id": "CUS-001", "ticket_id": "chosen"}]:
            self.assertEqual(self.client.post("/tickets", json=body).status_code, 422)
        self.create.assert_not_called()

    def test_database_unavailable(self):
        self.create.side_effect = OperationalError("private connection details")
        response = self.client.post("/tickets", json={"customer_id": "CUS-001"})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)
