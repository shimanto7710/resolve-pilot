from .data_process import ProcessedDocuments
import numpy as np

from langchain_core.documents import Document
from langchain_community.utils.math import cosine_similarity
from langchain_community.retrievers import BM25Retriever
from langchain_classic.retrievers.ensemble import EnsembleRetriever
from langchain_core.runnables import RunnableLambda


class Retriever:

    def __init__(self, data: ProcessedDocuments):
        self.data = data
        self.bm25_retriever = BM25Retriever.from_documents(
            documents=data.chunks,
            preprocess_func=lambda text: text.lower().split(),
            k=5,
        )
        self.ensemble_retriever = EnsembleRetriever(
            retrievers=[
                RunnableLambda(self._semantic_retrieve),
                self.bm25_retriever,
            ],
            weights=[0.5, 0.5],
            c=60,
            id_key="chunk_id",
        )

    def _semantic_retrieve(self, query_embedding: list[float], top_k: int = 5) -> list[Document]:
        results = self.semantic_search(query_embedding, top_k)

        return [doc for doc, score in results]

    def semantic_search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
    ) -> list[tuple[Document, float]]:

        scores = cosine_similarity(
            [query_embedding],
            self.data.embeddings,
        )[0]

        top_indices = np.argsort(scores)[::-1][:top_k]

        return [(self.data.chunks[i], float(scores[i])) for i in top_indices]

    def hybrid_search(
        self,
        query: str,
        query_embedding: list[float],
        top_k: int = 5,
    ) -> list[Document]:

        semantic_docs = self._semantic_retrieve(query_embedding, top_k)
        bm25_results = self.bm25_retriever.invoke(query)

        fused_results = self.ensemble_retriever.weighted_reciprocal_rank(
            [semantic_docs, bm25_results]
        )

        return fused_results[:top_k]
