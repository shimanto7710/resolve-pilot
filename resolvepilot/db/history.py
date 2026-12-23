from .connection import Database


class PostgresHistoryRepository:
    def __init__(self, db: Database):
        self.db = db

    def recent(self, customer_id: str, ticket_id: str, limit: int) -> list[tuple[str, str]]:
        """Read the latest completed turns in conversation order."""
        with self.db.connect() as conn:
            rows = conn.execute("""
                SELECT question, reply FROM public.conversation_turns
                WHERE customer_id = %s AND ticket_id = %s
                ORDER BY turn_id DESC LIMIT %s
            """, (customer_id, ticket_id, limit)).fetchall()
        return list(reversed(rows))

    def save(self, customer_id: str, ticket_id: str, question: str, reply: str,
             *, order_id: str | None = None) -> None:
        with self.db.connect() as conn:
            # Notebook sessions can supply a new ticket ID on their first turn.
            conn.execute("""
                INSERT INTO public.tickets AS t (customer_id, ticket_id, order_id)
                VALUES (%s, %s, %s)
                ON CONFLICT (customer_id, ticket_id)
                DO UPDATE SET updated_at = NOW(),
                              order_id = COALESCE(t.order_id, EXCLUDED.order_id)
            """, (customer_id, ticket_id, order_id))
            conn.execute("""
                INSERT INTO public.conversation_turns (customer_id, ticket_id, question, reply)
                VALUES (%s, %s, %s, %s)
            """, (customer_id, ticket_id, question, reply))
