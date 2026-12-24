from langchain_core.documents import Document

from .rag_settings import RAGSettings


class RelevanceFilter:

    def __init__(self, settings: RAGSettings):
        self.threshold = settings.relevance_threshold
        self.margin = settings.relevance_margin

    @staticmethod
    def cutoff(scores: list[float], threshold: float, margin: float | None) -> float:
        if not scores or margin is None:
            return threshold
        return max(threshold, max(scores) - margin)

    def filter(
        self,
        results: list[tuple[Document, float]],
    ) -> list[tuple[Document, float]]:

        scores = [score for _, score in results]
        cutoff = self.cutoff(scores, self.threshold, self.margin)
        return [(doc, score) for doc, score in results if score >= cutoff]
