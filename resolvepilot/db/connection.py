"""PostgreSQL connection and database checks."""

import os
import sys
from dataclasses import dataclass, field
from getpass import getpass
from pathlib import Path

import psycopg
from dotenv import dotenv_values


@dataclass(frozen=True)
class DatabaseConfig:
    host: str
    port: int
    dbname: str
    user: str
    password: str | None = field(repr=False)


@dataclass(frozen=True)
class DatabaseInfo:
    database: str
    user: str
    pgvector_version: str | None
    connection_closed: bool


class Database:
    def __init__(self, config: DatabaseConfig):
        self.config = config

    def connect(self) -> psycopg.Connection:
        """Use with db.connect() as conn to close the connection on exit."""
        return psycopg.connect(
            host=self.config.host,
            port=self.config.port,
            dbname=self.config.dbname,
            user=self.config.user,
            password=self.config.password,
            connect_timeout=5,
        )

    def check_connection(self) -> DatabaseInfo:
        """Run both checks on one short-lived connection."""
        with self.connect() as connection:
            database, user = self.get_database_info(connection)
            version = self.get_pgvector_version(connection)

        return DatabaseInfo(
            database=database,
            user=user,
            pgvector_version=version,
            connection_closed=connection.closed,
        )

    @staticmethod
    def get_database_info(connection: psycopg.Connection) -> tuple[str, str]:
        row = connection.execute("SELECT current_database(), current_user").fetchone()
        if row is None:
            raise RuntimeError("PostgreSQL returned no database information.")
        return row[0], row[1]

    @staticmethod
    def get_pgvector_version(connection: psycopg.Connection) -> str | None:
        row = connection.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()
        return row[0] if row else None


def database_from_env(*, prompt: bool | None = None) -> Database:
    """Read project defaults without exporting secrets or overriding the environment."""
    env_file = Path(__file__).resolve().parents[2] / ".env"
    settings = {**dotenv_values(env_file, interpolate=False), **os.environ}
    password = settings.get("PGPASSWORD") or None
    if prompt is None:
        prompt = sys.stdin is not None and sys.stdin.isatty()
    if not password and prompt and not settings.get("PGPASSFILE"):
        password = getpass("PostgreSQL password: ")
    return Database(DatabaseConfig(
        host=settings.get("PGHOST") or "localhost",
        port=int(settings.get("PGPORT") or "5432"),
        dbname=settings.get("PGDATABASE") or "resolvepilot",
        user=settings.get("PGUSER") or "postgres",
        password=password,
    ))
