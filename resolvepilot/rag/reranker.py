
from .rag_settings import RAGSettings
from langchain_core.documents import Document


class Reranker:

    def __init__(self, settings: RAGSettings):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(settings.reranker_model)

    @staticmethod
    def _ranking_text(doc: Document) -> str:
        """Include the policy title and section once, without the internal ID."""
        title = doc.metadata.get("document_title") or doc.metadata.get("title", "")
        section = doc.metadata.get("section", "")
        body = doc.page_content.strip()
        for heading in (title, section):
            first, _, rest = body.partition("\n")
            if heading and first.lstrip("# ").strip() == heading:
                body = rest.strip()

        heading = section.split("|", 1)[-1].strip()
        return "\n".join(part for part in (title, heading, body) if part)

    def rerank(
        self,
        query: str,
        documents: list[Document],
        top_k: int = 3,
    ) -> list[tuple[Document, float]]:

        if not documents or top_k <= 0:
            return []

        pairs = [(query, self._ranking_text(doc)) for doc in documents]

        scores = self.model.predict(pairs)

        results = [
            (doc, float(score)) for doc, score in zip(documents, scores, strict=True)
        ]

        results.sort(key=lambda item: item[1], reverse=True)

        return results[:top_k]
