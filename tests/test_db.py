import unittest
from unittest.mock import MagicMock, patch

from resolvepilot.db import Database, DatabaseConfig, DatabaseInfo


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(DatabaseConfig("localhost", 5432, "resolvepilot", "postgres", "test"))

    def test_connection_check(self):
        for row, version in [(("1.0.0",), "1.0.0"), (None, None)]:
            with self.subTest(version=version), patch.object(self.db, "connect") as connect:
                connection = connect.return_value.__enter__.return_value
                connection.closed = True
                connection.execute.return_value.fetchone.side_effect = [
                    ("resolvepilot", "postgres"), row
                ]
                info = self.db.check_connection()
                self.assertEqual(info, DatabaseInfo("resolvepilot", "postgres", version, True))
                connect.assert_called_once()
                connect.return_value.__exit__.assert_called_once()

    def test_query_failure_exits_context(self):
        context = MagicMock()
        context.__enter__.return_value.execute.side_effect = RuntimeError("query failed")
        with patch.object(self.db, "connect", return_value=context):
            with self.assertRaisesRegex(RuntimeError, "query failed"):
                self.db.check_connection()
        context.__exit__.assert_called_once()
