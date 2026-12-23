from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class AgentSettings(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    model: str = "qwen3:4b"
    base_url: str = "http://127.0.0.1:11434"

    temperature: float = Field(default=0.0, ge=0)
    context_size: int = Field(default=4096, gt=0)
    max_output_tokens: int = Field(default=1536, gt=0)
    timeout_seconds: float = Field(default=120.0, gt=0)

    reasoning: bool = False

    max_reply_chars: int = Field(default=1000, gt=0)
    history_limit: int = Field(default=3, gt=0)
    system_prompt_path: Path = Path(__file__).resolve().parents[2] / "prompts/agent.txt"
