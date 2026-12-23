"""Customer-scoped reads for the support workflow."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .connection import Database


class OrderFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    product: str
    delivery_status: Literal["delayed", "delivered", "in_transit"]
    expected_delivery_date: str


class LookupStatus(StrEnum):
    FOUND = "found"
    UNAVAILABLE = "unavailable"
    UNAUTHENTICATED = "unauthenticated"


class LookupResult(BaseModel):
    status: LookupStatus
    facts: OrderFacts | None = None


class PostgresOrderRepository:
    def __init__(self, db: Database):
        self.db = db

    def has_customer(self, customer_id: str) -> bool:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM public.customers WHERE customer_id = %s",
                (customer_id,),
            ).fetchone()
        return row is not None

    def lookup(self, customer_id: str, order_id: str) -> LookupResult:
        # Keep the customer row even when no order belongs to this customer.
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT o.order_id, o.product, o.delivery_status, o.expected_delivery_date
                FROM public.customers AS c
                LEFT JOIN public.orders AS o
                  ON o.customer_id = c.customer_id AND o.order_id = %s
                WHERE c.customer_id = %s
                """,
                (order_id, customer_id),
            ).fetchone()

        if row is None:
            return LookupResult(status=LookupStatus.UNAUTHENTICATED)
        if row[0] is None:
            return LookupResult(status=LookupStatus.UNAVAILABLE)

        facts = OrderFacts(
            product=row[1],
            delivery_status=row[2],
            expected_delivery_date=row[3].isoformat(),
        )
        return LookupResult(status=LookupStatus.FOUND, facts=facts)
