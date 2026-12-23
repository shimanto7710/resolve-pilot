"""Initialize shared ResolvePilot resources once per application process."""

import os

from resolvepilot.db.connection import database_from_env
from resolvepilot.db.history import PostgresHistoryRepository
from resolvepilot.db.orders import PostgresOrderRepository
from resolvepilot.new_agent.agent_graph import AgentGraph
from resolvepilot.new_agent.agent_settings import AgentSettings
from resolvepilot.new_agent.llm_service import LLMService
from resolvepilot.new_agent.tools import build_tools
from resolvepilot.rag import PolicyRAG


def setup_agent(
    settings: AgentSettings | None = None,
) -> tuple[AgentGraph, PostgresHistoryRepository]:
    if settings is None:
        settings = AgentSettings(
            base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        )

    db = database_from_env(prompt=False)
    rag = PolicyRAG.from_postgres(
        db,
        model=os.getenv("RAG_MODEL", "all-minilm"),
        base_url=settings.base_url,
    )
    tools = build_tools(PostgresOrderRepository(db), rag)
    agent = AgentGraph(LLMService(settings), tools)
    return agent, PostgresHistoryRepository(db)
