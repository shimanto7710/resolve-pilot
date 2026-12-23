"""ResolvePilot PostgreSQL tables."""

from contextlib import nullcontext

from psycopg import Connection

from .connection import Database


def create_policy_tables(db: Database, *, connection: Connection | None = None) -> None:
    # One transaction for both tables and the foreign-key index.
    transaction = db.connect() if connection is None else nullcontext(connection)
    with transaction as connection:
        if db.get_pgvector_version(connection) is None:
            raise RuntimeError("Enable the vector extension in this database first.")

        connection.execute("""
            CREATE TABLE IF NOT EXISTS public.policies (
                policy_id   TEXT PRIMARY KEY,
                title       TEXT NOT NULL,
                content     TEXT NOT NULL,
                version     TEXT NOT NULL,
                metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS public.policy_chunks (
                chunk_id          TEXT PRIMARY KEY,
                policy_id         TEXT NOT NULL REFERENCES public.policies(policy_id),
                section           TEXT,
                content           TEXT NOT NULL,
                content_hash      TEXT NOT NULL,
                embedding         VECTOR(384) NOT NULL,
                heading_embedding VECTOR(384) NOT NULL,
                embedding_model   TEXT NOT NULL,
                created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_policy_chunks_policy_id
            ON public.policy_chunks (policy_id)
        """)


def create_store_tables(connection: Connection) -> None:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS public.customers (
            customer_id TEXT PRIMARY KEY,
            name        TEXT NOT NULL CHECK (btrim(name) <> ''),
            email       TEXT NOT NULL UNIQUE CHECK (btrim(email) <> ''),
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS public.orders (
            order_id               TEXT PRIMARY KEY,
            customer_id            TEXT NOT NULL REFERENCES public.customers(customer_id),
            product                TEXT NOT NULL CHECK (btrim(product) <> ''),
            amount_eur             NUMERIC(12, 2) CHECK (amount_eur >= 0),
            payment_status         TEXT,
            delivery_status        TEXT NOT NULL CHECK (btrim(delivery_status) <> ''),
            expected_delivery_date DATE NOT NULL,
            delivered_at           DATE,
            created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON public.orders (customer_id)
    """)
    create_ticket_table(connection)
    create_history_table(connection)


def create_ticket_table(connection: Connection) -> None:
    # The composite key prevents linking another customer's order to a ticket.
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_customer_order
        ON public.orders (customer_id, order_id)
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS public.tickets (
            ticket_id   TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text
                        CHECK (btrim(ticket_id) <> ''),
            customer_id TEXT NOT NULL REFERENCES public.customers(customer_id),
            order_id    TEXT,
            status      TEXT NOT NULL DEFAULT 'open'
                        CHECK (status IN ('open', 'pending', 'closed')),
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (customer_id, ticket_id),
            FOREIGN KEY (customer_id, order_id)
                REFERENCES public.orders (customer_id, order_id)
        )
    """)


def create_history_table(connection: Connection) -> None:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS public.conversation_turns (
            turn_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            customer_id TEXT NOT NULL REFERENCES public.customers(customer_id),
            ticket_id TEXT NOT NULL CHECK (btrim(ticket_id) <> ''),
            question TEXT NOT NULL CHECK (btrim(question) <> ''),
            reply TEXT NOT NULL CHECK (btrim(reply) <> ''),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_conversation_turns_ticket
        ON public.conversation_turns (customer_id, ticket_id, turn_id DESC)
    """)
    # Backfill existing text IDs once, before enforcing ticket ownership.
    connection.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conrelid = 'public.conversation_turns'::regclass
                  AND conname = 'fk_turns_ticket'
            ) THEN
                INSERT INTO public.tickets (customer_id, ticket_id, created_at, updated_at)
                SELECT customer_id, ticket_id, MIN(created_at), MAX(created_at)
                FROM public.conversation_turns
                GROUP BY customer_id, ticket_id
                ON CONFLICT (ticket_id) DO NOTHING;

                ALTER TABLE public.conversation_turns ADD CONSTRAINT fk_turns_ticket
                    FOREIGN KEY (customer_id, ticket_id)
                    REFERENCES public.tickets (customer_id, ticket_id);
            END IF;
        END $$;
    """)
