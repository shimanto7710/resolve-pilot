"""SQL operations for the 384-dimensional policy schema."""

import json
from collections.abc import Iterator

import numpy as np
from psycopg import Connection
from psycopg.types.json import Jsonb
from langchain_core.documents import Document

from .connection import Database


def vector_literal(values: list[float]) -> str:
    vector = np.asarray(values, dtype=np.float32)
    if vector.shape != (384,) or not np.isfinite(vector).all() or not vector.any():
        raise ValueError("Expected a finite nonzero 384-dimensional vector")
    return json.dumps(vector.tolist())


class PostgresPolicyRepository:
    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def get_existing_chunks(conn: Connection, policy_id: str) -> dict:
        rows = conn.execute("""
            SELECT c.chunk_id, c.content_hash, coalesce(c.section, p.title), c.embedding_model
            FROM public.policy_chunks c JOIN public.policies p USING (policy_id)
            WHERE c.policy_id = %s
        """, (policy_id,))
        return {key: (digest, heading, model) for key, digest, heading, model in rows}

    @staticmethod
    def upsert_policy(conn: Connection, doc: Document) -> None:
        meta = doc.metadata
        conn.execute("""
            INSERT INTO public.policies AS p (policy_id, title, content, version, metadata)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (policy_id) DO UPDATE SET
                title=excluded.title, content=excluded.content, version=excluded.version,
                metadata=excluded.metadata, updated_at=now()
            WHERE (p.title, p.content, p.version, p.metadata) IS DISTINCT FROM
                  (excluded.title, excluded.content, excluded.version, excluded.metadata)
        """, (meta["policy_id"], meta["title"], doc.page_content, str(meta["version"]), Jsonb(meta)))

    @staticmethod
    def upsert_chunks(conn: Connection, chunks: list[Document], bodies: list[list[float]],
                      headings: list[list[float]], model: str) -> None:
        with conn.cursor() as cursor:
            for chunk, body, heading in zip(chunks, bodies, headings, strict=True):
                meta = chunk.metadata
                cursor.execute("""
                    INSERT INTO public.policy_chunks AS c
                        (chunk_id, policy_id, section, content, content_hash,
                         embedding, heading_embedding, embedding_model)
                    VALUES (%s, %s, %s, %s, %s, %s::vector, %s::vector, %s)
                    ON CONFLICT (chunk_id) DO UPDATE SET
                        section=excluded.section, content=excluded.content,
                        content_hash=excluded.content_hash, embedding=excluded.embedding,
                        heading_embedding=excluded.heading_embedding,
                        embedding_model=excluded.embedding_model, updated_at=now()
                    WHERE c.policy_id = excluded.policy_id
                """, (chunk.id, meta["policy_id"], meta.get("section"), chunk.page_content,
                      meta["content_hash"], vector_literal(body), vector_literal(heading), model))
                if cursor.rowcount != 1:
                    raise ValueError(f"Chunk belongs to another policy: {chunk.id}")

    @staticmethod
    def delete_removed_chunks(conn: Connection, policy_id: str, ids: list[str]) -> int:
        if not ids:
            return 0
        return conn.execute("""
            DELETE FROM public.policy_chunks
            WHERE policy_id = %s AND chunk_id = ANY(%s)
        """, (policy_id, ids)).rowcount

    def load_documents(self) -> list[Document]:
        with self.db.connect() as conn:
            rows = conn.execute("""
                SELECT content, metadata FROM public.policies ORDER BY policy_id
            """)
            return [Document(page_content=text, metadata=meta) for text, meta in rows]

    def load_chunks_with_vectors(
        self, model: str
    ) -> Iterator[tuple[Document, list[float]]]:
        with self.db.connect() as conn:
            rows = conn.execute("""
                SELECT c.chunk_id, c.content, c.section, c.content_hash, p.metadata,
                       c.embedding::text, c.embedding_model
                FROM public.policy_chunks c JOIN public.policies p USING (policy_id)
                ORDER BY c.chunk_id
            """)
            for key, content, section, digest, meta, body, saved_model in rows:
                if saved_model != model:
                    raise ValueError("Stored model mismatch. Sync all policies with the selected model.")
                meta.update(chunk_id=key, content_hash=digest)
                if section is not None:
                    meta["section"] = section
                chunk = Document(id=key, page_content=content, metadata=meta)
                yield chunk, json.loads(body)
