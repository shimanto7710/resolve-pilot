"""Set up ResolvePilot tables, demo records and policy embeddings."""

import argparse
import os
from pathlib import Path

from resolvepilot.db.connection import Database, database_from_env
from resolvepilot.db.schema import create_policy_tables, create_store_tables
from resolvepilot.db.seed import seed_store


def build_ingestion_service(db: Database):
    from langchain_ollama import OllamaEmbeddings

    from resolvepilot.db.policies import PostgresPolicyRepository
    from resolvepilot.rag.ingestion import PolicyIngestionService
    from resolvepilot.rag.data_process import DocumentProcessor
    from resolvepilot.rag.rag_settings import RAGSettings

    path = Path(__file__).resolve().parent / os.getenv(
        "RAG_POLICY_DIR", "data/policies"
    )
    settings = RAGSettings(
        policy_directory=path,
        embedding_model=os.getenv("RAG_MODEL", "all-minilm"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
    )
    embeddings = OllamaEmbeddings(
        model=settings.embedding_model,
        base_url=settings.ollama_base_url,
        client_kwargs={"timeout": 120.0},
    )
    processor = DocumentProcessor(settings, embeddings=embeddings)
    return PolicyIngestionService(processor, PostgresPolicyRepository(db))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--schema-only", action="store_true", help="Create all tables without data"
    )
    modes.add_argument(
        "--seed-only", action="store_true", help="Set up demo customers and orders"
    )
    modes.add_argument(
        "--policies-only", action="store_true", help="Set up and sync policies"
    )
    args = parser.parse_args(argv)

    db = database_from_env()
    seed_counts = None
    results = []
    with db.connect() as connection:
        if not args.policies_only:
            create_store_tables(connection)
        if not args.seed_only:
            create_policy_tables(db, connection=connection)

        if not args.schema_only:
            if not args.policies_only:
                seed_counts = seed_store(connection)
            if not args.seed_only:
                service = build_ingestion_service(db)
                results = service.sync_policies(connection=connection)

    print(f"Database setup complete: {db.config.dbname}")
    if seed_counts is not None:
        customers, orders = seed_counts
        print(f"Customers added: {customers}")
        print(f"Orders added: {orders}")
    for result in results:
        print(
            f"{result.policy_id}: embedded={result.embedded}, "
            f"reused={result.reused}, removed={result.removed}"
        )


if __name__ == "__main__":
    main()
