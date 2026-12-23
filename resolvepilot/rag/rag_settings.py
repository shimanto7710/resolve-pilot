from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RAGSettings(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    policy_directory: Path = Path("data/policies")
    data_source: Literal["local", "postgres"] = "local"
    embedding_model: str = "all-minilm"
    ollama_base_url: str = "http://localhost:11434"
    file_pattern: str = "*.md"
    encoding: str = "utf-8"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    relevance_threshold: float = -6.0
    relevance_margin: float | None = Field(default=1.0, ge=0)
