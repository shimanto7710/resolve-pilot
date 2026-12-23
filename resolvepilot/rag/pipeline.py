from pathlib import Path
from langchain_core.retrievers import BaseRetriever
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from pydantic import ConfigDict

from .rag_settings import RAGSettings
from typing import NotRequired, TypedDict

from langchain_core.documents import Document
from langgraph.graph import END, START, StateGraph

from .data_process import DocumentProcessor
from .relevance_filter import RelevanceFilter
from .reranker import Reranker
from .retriever import Retriever


class SearchState(TypedDict):
    query: str
    top_k: int
    candidates: NotRequired[list[Document]]
    ranked: NotRequired[list[tuple[Document, float]]]
    results: NotRequired[list[tuple[Document, float]]]


class PolicyRAG:
    def __init__(self, processor: DocumentProcessor):
        self.processor = processor
        data = processor.prepare_documents()
        self.retriever = Retriever(data)
        self.reranker = Reranker(processor.settings)
        self.relevance_filter = RelevanceFilter(processor.settings)

        builder = StateGraph(SearchState)
        builder.add_node("retrieve", self._retrieve)
        builder.add_node("rerank", self._rerank)
        builder.add_node("filter", self._filter)

        builder.add_edge(START, "retrieve")
        builder.add_edge("retrieve", "rerank")
        builder.add_edge("rerank", "filter")
        builder.add_edge("filter", END)
        self.graph = builder.compile()

    @classmethod
    def from_directory(cls, path: str | Path, **options) -> "PolicyRAG":
        settings = RAGSettings(policy_directory=Path(path), **options)
        return cls(DocumentProcessor(settings))

    @classmethod
    def from_postgres(cls, db, model: str = "all-minilm",
                      base_url: str = "http://localhost:11434", **options) -> "PolicyRAG":
        from resolvepilot.db.policies import PostgresPolicyRepository

        settings = RAGSettings(
            data_source="postgres",
            embedding_model=model,
            ollama_base_url=base_url,
            **options,
        )
        return cls(DocumentProcessor(settings, PostgresPolicyRepository(db)))

    def _retrieve(self, state: SearchState) -> dict:
        query = state["query"]
        embedding = self.processor.embed_query(query)
        candidates = self.retriever.hybrid_search(
            query, embedding, top_k=max(5, state["top_k"])
        )
        return {"candidates": candidates}

    def _rerank(self, state: SearchState) -> dict:
        ranked = self.reranker.rerank(
            state["query"], state["candidates"], top_k=state["top_k"]
        )
        return {"ranked": ranked}

    def _filter(self, state: SearchState) -> dict:
        return {"results": self.relevance_filter.filter(state["ranked"])}

    def search(self, query: str, top_k: int = 3) -> list[tuple[Document, float]]:
        query = query.strip()
        if not query or top_k <= 0:
            return []
        result = self.graph.invoke({"query": query, "top_k": top_k})
        return result["results"]


class PolicyRetriever(BaseRetriever):
    """Expose only the filtered documents via LangChain invoke()."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    rag: PolicyRAG
    top_k: int = 3

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        return [
            doc.model_copy(update={"metadata": {**doc.metadata, "score": score}})
            for doc, score in self.rag.search(query, self.top_k)
        ]
