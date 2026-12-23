"""Small deterministic tests without an Ollama server."""

import unittest
from unittest.mock import patch
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from resolvepilot.rag import PolicyRAG, PolicyRetriever
from resolvepilot.rag.evaluation import RetrievalEvaluator
from resolvepilot.rag.relevance_filter import RelevanceFilter
from resolvepilot.rag.rag_settings import RAGSettings

DATA = Path(__file__).resolve().parents[1] / "data"


class TestEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] if "DT-DEL-02" in text else [0.0, 1.0] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [-1.0, 0.0] if text == "unrelated" else [1.0, 0.0]


class PolicyRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch("resolvepilot.rag.data_process.OllamaEmbeddings", return_value=TestEmbeddings()), \
             patch("resolvepilot.rag.reranker.Reranker.__init__", return_value=None):
            cls.rag = PolicyRAG.from_directory(DATA / "policies")

        def predict(pairs):
            return [2.0 if q == "DT-DEL-02" and "Why is my parcel late?" in text and q not in text else -10.0 for q, text in pairs]

        from unittest.mock import Mock
        cls.rag.reranker.model = Mock(predict=predict)
        cls.retriever = PolicyRetriever(rag=cls.rag)

    def test_invoke_returns_filtered_documents(self):
        query = "DT-DEL-02"
        results = self.rag.search(query)
        self.assertEqual([(doc.id, score) for doc, score in results], [(query, 2.0)])
        docs = self.retriever.invoke(query)
        self.assertEqual([doc.id for doc in docs], [query])
        self.assertEqual(docs[0].metadata["score"], 2.0)
        self.assertEqual(self.retriever.invoke("unrelated"), [])

    def test_filter_includes_boundary(self):
        doc = Document(page_content="sample")
        filt = RelevanceFilter(RAGSettings(relevance_threshold=-6, relevance_margin=1))
        self.assertEqual(filt.filter([(doc, -6), (doc, -7)]), [(doc, -6)])
        self.assertEqual(filt.filter([(doc, 3), (doc, 2), (doc, 1)]), [(doc, 3), (doc, 2)])
        with self.assertRaises(ValueError):
            RAGSettings(relevance_margin=-1)

    def test_invalid_queries(self):
        self.assertEqual(self.rag.search(" "), [])
        self.assertEqual(self.rag.search("test", top_k=0), [])

    def test_duplicate_sections(self):
        processor = self.rag.processor
        document = processor.load_documents()[0]
        with self.assertRaisesRegex(ValueError, "Duplicate chunk ID"):
            processor.chunk_documents([document, document])

    def test_evaluation_labels_exist(self):
        evaluator = RetrievalEvaluator(self.rag)
        ids = {doc.id for doc in self.rag.retriever.data.chunks}
        for path in (DATA / "evaluation").glob("*.json"):
            rows = evaluator.evaluate(path)
            self.assertTrue(rows)
            for row in rows:
                self.assertTrue(set(row["expected"]) <= ids)
