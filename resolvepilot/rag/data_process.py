import hashlib
import re
from typing import TYPE_CHECKING, Literal, NamedTuple

import yaml
from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter

from .rag_settings import RAGSettings

if TYPE_CHECKING:
    from resolvepilot.db.policies import PostgresPolicyRepository


class ProcessedDocuments(NamedTuple):
    chunks: list[Document]
    embeddings: list[list[float]]


class DocumentProcessor:

    def __init__(
        self,
        settings: RAGSettings,
        repository: "PostgresPolicyRepository | None" = None,
        *,
        embeddings: Embeddings | None = None,
    ):
        self.settings = settings
        self.repository = repository

        self.embedding_model = embeddings if embeddings is not None else OllamaEmbeddings(
            model=settings.embedding_model,
            base_url=settings.ollama_base_url,
        )

        self.splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[("#", "document_title"), ("##", "section")],
            strip_headers=False,
        )

    def _repository(self) -> "PostgresPolicyRepository":
        if self.repository is None:
            raise ValueError("Provide a PostgreSQL repository for database operations.")
        return self.repository

    def load_documents(self) -> list[Document]:
        if self.settings.data_source == "postgres":
            return self._repository().load_documents()
        return self.load_local_documents()

    def load_local_documents(self) -> list[Document]:
        loader = DirectoryLoader(
            path=str(self.settings.policy_directory),
            glob=self.settings.file_pattern,
            loader_cls=TextLoader,
            loader_kwargs={"encoding": self.settings.encoding},
        )
        return [self.extract_metadata(doc) for doc in loader.load()]

    @staticmethod
    def extract_metadata(doc: Document) -> Document:
        lines = doc.page_content.splitlines()
        if not lines or lines[0].strip() != "---":
            raise ValueError(f"Missing YAML header in {doc.metadata.get('source')}")

        # Only a separate delimiter line ends the YAML header.
        try:
            end = lines.index("---", 1)
        except ValueError as exc:
            raise ValueError(f"Unclosed YAML header in {doc.metadata.get('source')}") from exc
        header = "\n".join(lines[1:end])
        metadata = yaml.safe_load(header) or {}
        if not isinstance(metadata, dict) or not all(
            isinstance(metadata.get(key), str) and metadata[key].strip()
            for key in ("policy_id", "title")
        ):
            raise ValueError(f"Expected policy_id and title in {doc.metadata.get('source')}")
        doc.metadata.update(metadata)
        doc.page_content = "\n".join(lines[end + 1:]).strip()
        return doc

    def chunk_documents(self, documents: list[Document]) -> list[Document]:
        chunks: list[Document] = []
        seen: set[str] = set()
        for doc in documents:
            policy_id = doc.metadata["policy_id"]
            for chunk in self.splitter.split_text(doc.page_content):
                chunk.metadata = doc.metadata | chunk.metadata
                section = chunk.metadata.get("section")
                if section is None:
                    chunk_id = f"{policy_id}-INTRO"
                else:
                    chunk_id = section.split("|", 1)[0].strip()
                    if not re.fullmatch(rf"{re.escape(policy_id)}-[0-9]+", chunk_id):
                        raise ValueError(f"Invalid section ID in {policy_id}: {section}")

                if chunk_id in seen:
                    raise ValueError(f"Duplicate chunk ID: {chunk_id}")
                seen.add(chunk_id)
                chunk.id = chunk_id
                chunk.metadata["chunk_id"] = chunk_id
                chunk.metadata["content_hash"] = hashlib.sha256(
                    chunk.page_content.encode("utf-8")
                ).hexdigest()
                chunks.append(chunk)
        return chunks

    def embed_query(self, query: str) -> list[float]:
        return self.embedding_model.embed_query(query)

    def prepare_documents(
        self, source: Literal["local", "db", "postgres"] | None = None
    ) -> ProcessedDocuments:
        """Override the configured data source for this call only."""
        if source is None:
            source = self.settings.data_source
        if source == "local":
            chunks = self.chunk_documents(self.load_local_documents())
            texts = [chunk.page_content for chunk in chunks]
            return ProcessedDocuments(chunks, self.embedding_model.embed_documents(texts))
        if source not in ("db", "postgres"):
            raise ValueError("Expected 'local', 'db', or 'postgres'.")

        chunks, embeddings = [], []
        for chunk, vector in self._repository().load_chunks_with_vectors(
            self.settings.embedding_model
        ):
            chunks.append(chunk)
            embeddings.append(vector)
        if not chunks:
            raise ValueError("No stored policy chunks. Run python setup_db.py --policies-only first.")
        return ProcessedDocuments(chunks, embeddings)
