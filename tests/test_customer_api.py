import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from psycopg import OperationalError

from resolvepilot.app.main import app
from resolvepilot.db.customers import Customer


class CustomerApiTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("resolvepilot.app.main.setup_agent", return_value=(Mock(), Mock())))
        self.client = self.enterContext(TestClient(app))
        self.create = self.enterContext(patch.object(app.state.customers, "create"))
        self.body = {"name": "Sam", "email": "sam@example.com"}

    def test_create_customer(self):
        customer = Customer(customer_id="CUS-001", created_at=datetime.now(timezone.utc), **self.body)
        self.create.return_value = customer
        response = self.client.post("/customers", json={**self.body, "name": " Sam "})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), customer.model_dump(mode="json"))
        self.create.assert_called_once_with("Sam", "sam@example.com")

    def test_invalid_input(self):
        for fields in [{"name": " "}, {"email": "invalid"}, {"customer_id": "CUS-001"}]:
            response = self.client.post("/customers", json={**self.body, **fields})
            self.assertEqual(response.status_code, 422)
        self.create.assert_not_called()

    def test_duplicate_email(self):
        self.create.return_value = None
        self.assertEqual(self.client.post("/customers", json=self.body).status_code, 409)

    def test_database_unavailable(self):
        self.create.side_effect = OperationalError("private connection details")
        response = self.client.post("/customers", json=self.body)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)
