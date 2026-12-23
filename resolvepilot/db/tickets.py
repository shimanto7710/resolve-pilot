from datetime import datetime
from typing import Literal

from psycopg.rows import dict_row
from pydantic import BaseModel

from .connection import Database


class Ticket(BaseModel):
    ticket_id: str
    customer_id: str
    order_id: str | None
    status: Literal["open", "pending", "closed"]
    created_at: datetime
    updated_at: datetime


class PostgresTicketRepository:
    def __init__(self, db: Database):
        self.db = db

    def create(self, customer_id: str) -> Ticket | None:
        """Create a ticket only if the customer exists."""
        with self.db.connect() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""
                INSERT INTO public.tickets (customer_id)
                SELECT customer_id FROM public.customers WHERE customer_id = %s
                RETURNING ticket_id, customer_id, order_id, status, created_at, updated_at
            """, (customer_id,))
            row = cursor.fetchone()
            return Ticket.model_validate(row) if row else None

    def get(self, customer_id: str, ticket_id: str) -> Ticket | None:
        with self.db.connect() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""
                SELECT ticket_id, customer_id, order_id, status, created_at, updated_at
                FROM public.tickets WHERE customer_id = %s AND ticket_id = %s
            """, (customer_id, ticket_id))
            row = cursor.fetchone()
            return Ticket.model_validate(row) if row else None
