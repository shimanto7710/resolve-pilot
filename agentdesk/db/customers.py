from datetime import datetime
from uuid import uuid4

from psycopg.rows import dict_row
from pydantic import BaseModel

from .connection import Database


class Customer(BaseModel):
    customer_id: str
    name: str
    email: str
    created_at: datetime


class PostgresCustomerRepository:
    def __init__(self, db: Database):
        self.db = db

    def create(self, name: str, email: str) -> Customer | None:
        """Return None if the email is already registered."""
        with self.db.connect() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""
                INSERT INTO public.customers (customer_id, name, email)
                VALUES (%s, %s, %s)
                ON CONFLICT (email) DO NOTHING
                RETURNING customer_id, name, email, created_at
            """, (f"CUS-{uuid4()}", name, email.lower()))
            row = cursor.fetchone()
            return Customer.model_validate(row) if row else None
