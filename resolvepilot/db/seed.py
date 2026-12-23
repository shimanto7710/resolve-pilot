"""Insert missing synthetic customers and orders."""

import json
from decimal import Decimal
from pathlib import Path

from psycopg import Connection


STORE_FILE = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "store.json"


def seed_store(connection: Connection, path: Path = STORE_FILE) -> tuple[int, int]:
    data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    if data.get("synthetic") is not True:
        raise ValueError("Expected a synthetic store fixture.")

    customers_added = 0
    orders_added = 0
    for customer_id in data["customers"]:
        profile = data["customer_profiles"][customer_id]
        row = connection.execute("""
            INSERT INTO public.customers (customer_id, name, email)
            VALUES (%s, %s, %s)
            ON CONFLICT (customer_id) DO NOTHING
        """, (customer_id, profile["name"], profile["email"]))
        customers_added += row.rowcount

        # Do not attach demo orders to an unrelated account with the same ID.
        if not row.rowcount:
            existing = connection.execute(
                "SELECT email FROM public.customers WHERE customer_id = %s",
                (customer_id,),
            ).fetchone()
            if existing != (profile["email"],):
                raise ValueError(f"Customer ID belongs to another account: {customer_id}")

    for order_id, order in data["orders"].items():
        if order["customer_id"] not in data["customers"]:
            raise ValueError(f"Unknown customer for order {order_id}")
        details = data.get("order_details", {}).get(order_id, {})
        row = connection.execute("""
            INSERT INTO public.orders (
                order_id, customer_id, product, amount_eur, payment_status,
                delivery_status, expected_delivery_date, delivered_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (order_id) DO NOTHING
        """, (
            order_id, order["customer_id"], order["product"], details.get("amount_eur"),
            details.get("payment_status"), order["delivery_status"],
            order["expected_delivery_date"], details.get("delivered_at"),
        ))
        orders_added += row.rowcount
    return customers_added, orders_added
