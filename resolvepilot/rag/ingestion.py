"""Sync Markdown policies into PostgreSQL without re-embedding unchanged sections."""

from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from psycopg import Connection

from langchain_core.documents import Document

from resolvepilot.db.policies import PostgresPolicyRepository
from .data_process import DocumentProcessor


@dataclass(frozen=True)
class SyncResult:
    policy_id: str
    embedded: int
    reused: int
    removed: int


class PolicyIngestionService:
    def __init__(self, processor: DocumentProcessor, target: PostgresPolicyRepository):
        self.processor = processor
        self.target = target

    def save_policy(self, document: Document) -> SyncResult:
        return self.sync_policies([document])[0]

    def sync_policies(
        self,
        documents: list[Document] | None = None,
        *,
        connection: Connection | None = None,
    ) -> list[SyncResult]:
        docs = self.processor.load_local_documents() if documents is None else documents
        if not docs:
            raise ValueError("No policy files found")
        by_id = {}
        for doc in docs:
            meta = doc.metadata.copy()
            key = meta["policy_id"]
            if key in by_id or not meta.get("version") or not doc.page_content.strip():
                raise ValueError(f"Duplicate policy ID, empty body or missing version: {key}")
            if meta.get("source"):
                meta["source"] = Path(meta["source"]).name
            by_id[key] = doc.model_copy(update={"metadata": meta})

        # Serialize ingestion jobs; readers only see a complete committed batch.
        transaction = self.target.db.connect() if connection is None else nullcontext(connection)
        with transaction as conn:
            conn.execute("SELECT pg_advisory_xact_lock(hashtext('resolvepilot.policy_sync'))")
            return [self._sync_one(conn, doc) for doc in by_id.values()]

    def _sync_one(self, conn, doc: Document) -> SyncResult:
        key = doc.metadata["policy_id"]
        chunks = self.processor.chunk_documents([doc])
        if not chunks:
            raise ValueError(f"Empty policy: {key}")

        model = self.processor.settings.embedding_model
        existing = self.target.get_existing_chunks(conn, key)
        changed = []
        headings = []
        for chunk in chunks:
            meta = chunk.metadata
            heading = meta.get("section") or meta["title"]
            signature = (meta["content_hash"], heading, model)
            if existing.pop(chunk.id, None) != signature:
                changed.append(chunk)
                headings.append(heading)

        self.target.upsert_policy(conn, doc)
        if changed:
            embeddings = self.processor.embedding_model
            bodies = embeddings.embed_documents([item.page_content for item in changed])
            vectors = embeddings.embed_documents(headings)
            self.target.upsert_chunks(conn, changed, bodies, vectors, model)
        removed = self.target.delete_removed_chunks(conn, key, list(existing))
        return SyncResult(key, len(changed), len(chunks) - len(changed), removed)
