"""Integration test using a disposable PostgreSQL database with vector enabled."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from resolvepilot.db.connection import database_from_env
from resolvepilot.db.policies import PostgresPolicyRepository
from resolvepilot.db.schema import create_policy_tables
from resolvepilot.rag.ingestion import PolicyIngestionService
from resolvepilot.rag.data_process import DocumentProcessor
from resolvepilot.rag.rag_settings import RAGSettings


class CountingEmbeddings(Embeddings):
    count = 0

    def embed_documents(self, texts):
        self.count += len(texts)
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        return [1.0] + [0.0] * 383


@unittest.skipUnless(os.getenv("RUN_PG_TESTS") == "1", "Requires disposable PostgreSQL")
class IngestionTests(unittest.TestCase):
    def test_incremental_sync_and_rollback(self):
        db = database_from_env()
        create_policy_tables(db)
        key = "TEST-" + uuid4().hex
        target = PostgresPolicyRepository(db)
        embeddings = CountingEmbeddings()
        with TemporaryDirectory() as tmp:
            settings = RAGSettings(policy_directory=Path(tmp), embedding_model="test-model")
            processor = DocumentProcessor(settings, embeddings=embeddings)
            service = PolicyIngestionService(processor, target)
            doc = Document(
                metadata={"policy_id": key, "title": "Sample", "version": "1"},
                page_content=f"# Sample\n\nIntro\n\n## {key}-01 | First\n\nOne\n\n## {key}-02 | Last\n\nTwo",
            )
            self.assertEqual(service.save_policy(doc).embedded, 3)
            self.assertEqual(service.save_policy(doc).reused, 3)
            self.assertEqual(embeddings.count, 6)
            doc.page_content = doc.page_content.replace("One", "Changed").split(f"## {key}-02")[0]
            result = service.save_policy(doc)
            self.assertEqual((result.embedded, result.reused, result.removed), (1, 1, 1))
            self.assertEqual(embeddings.count, 8)
            old_content = doc.page_content
            doc.page_content += "Rejected"
            embeddings.embed_query = lambda text: [1.0]
            with self.assertRaises(ValueError):
                service.save_policy(doc)
            with db.connect() as conn:
                saved = conn.execute(
                    "SELECT content FROM public.policies WHERE policy_id = %s", (key,)
                ).fetchone()
                self.assertEqual(saved, (old_content,))
                self.assertEqual(len(target.get_existing_chunks(conn, key)), 2)
                conn.execute("DELETE FROM public.policy_chunks WHERE policy_id = %s", (key,))
                conn.execute("DELETE FROM public.policies WHERE policy_id = %s", (key,))
