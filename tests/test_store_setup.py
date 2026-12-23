"""Exercise the setup script on temporary tables in a disposable database."""

import os
import unittest
from contextlib import nullcontext
from unittest.mock import Mock
from uuid import UUID

from psycopg.errors import ForeignKeyViolation, CheckViolation
from resolvepilot.db.history import PostgresHistoryRepository

from resolvepilot.db.connection import database_from_env
from resolvepilot.db.orders import LookupStatus, PostgresOrderRepository
from resolvepilot.db.schema import create_store_tables
from resolvepilot.db.seed import seed_store


@unittest.skipUnless(os.getenv("RUN_PG_TESTS") == "1", "Requires disposable PostgreSQL")
class StoreSetupTests(unittest.TestCase):
    def test_seed_twice_preserves_order_updates(self):
        with database_from_env().connect() as conn:
            try:
                self.assertIsNone(conn.execute("SELECT to_regclass('public.orders')").fetchone()[0])
                self.assertIsNone(conn.execute("SELECT to_regclass('public.customers')").fetchone()[0])
                create_store_tables(conn)
                self.assertEqual(seed_store(conn), (2, 3))
                conn.execute("UPDATE public.orders SET delivery_status='in_transit' WHERE order_id='ORD-1001'")
                create_store_tables(conn)
                self.assertEqual(seed_store(conn), (0, 0))
                row = conn.execute("""
                    SELECT customer_id, delivery_status FROM public.orders
                    WHERE order_id='ORD-1001'
                """).fetchone()
                self.assertEqual(row, ("CUS-001", "in_transit"))
                conn.execute("UPDATE public.customers SET email='other@example.com' WHERE customer_id='CUS-001'")
                with self.assertRaisesRegex(ValueError, "another account"):
                    seed_store(conn)
            finally:
                conn.rollback()

    def test_customer_scoped_lookup(self):
        with database_from_env().connect() as conn:
            try:
                self.assertIsNone(conn.execute("SELECT to_regclass('public.orders')").fetchone()[0])
                self.assertIsNone(conn.execute("SELECT to_regclass('public.customers')").fetchone()[0])
                create_store_tables(conn)
                seed_store(conn)

                # Keep reads inside this test's uncommitted transaction.
                db = Mock()
                db.connect.return_value = nullcontext(conn)
                orders = PostgresOrderRepository(db)
                self.assertTrue(orders.has_customer("CUS-001"))
                self.assertFalse(orders.has_customer("missing"))
                result = orders.lookup("CUS-001", "ORD-1001")
                self.assertEqual(result.status, LookupStatus.FOUND)
                self.assertEqual(result.facts.product, "Wireless Keyboard")
                self.assertEqual(result.facts.expected_delivery_date, "2026-12-08")

                for order_id in ("ORD-1003", "ORD-9999"):
                    result = orders.lookup("CUS-001", order_id)
                    self.assertEqual(result.status, LookupStatus.UNAVAILABLE)
                    self.assertIsNone(result.facts)
                self.assertEqual(
                    orders.lookup("missing", "ORD-1001").status, LookupStatus.UNAUTHENTICATED
                )
            finally:
                conn.rollback()

    def test_ticket_history_and_order_ownership(self):
        with database_from_env().connect() as conn:
            try:
                create_store_tables(conn)
                seed_store(conn)
                create_store_tables(conn)
                ticket_id, status, order_id = conn.execute("""
                    INSERT INTO public.tickets (customer_id) VALUES ('CUS-001')
                    RETURNING ticket_id, status, order_id
                """).fetchone()
                self.assertEqual(UUID(ticket_id).version, 4)
                self.assertEqual((status, order_id), ("open", None))
                db = Mock()
                db.connect.return_value = nullcontext(conn)
                history = PostgresHistoryRepository(db)
                history.save("CUS-001", ticket_id, "Hello", "Hi")
                self.assertEqual(history.recent("CUS-001", ticket_id, 3), [("Hello", "Hi")])
                self.assertEqual(history.recent("CUS-002", ticket_id, 3), [])
                with self.assertRaises(ForeignKeyViolation), conn.transaction():
                    conn.execute("UPDATE public.tickets SET order_id = 'ORD-1003' WHERE ticket_id = %s", (ticket_id,))
                with self.assertRaises(CheckViolation), conn.transaction():
                    conn.execute("UPDATE public.tickets SET status = 'unknown' WHERE ticket_id = %s", (ticket_id,))
            finally:
                conn.rollback()
