import re

from langchain_core.runnables import RunnableConfig
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from resolvepilot.db.history import PostgresHistoryRepository

from .agent_graph import AgentGraph
from .agent_state import AgentState


_LONG_ORDER_ID = re.compile(r"\bORD-\d{5,}\b", re.IGNORECASE)


def remove_order_examples(reply: str) -> str:
    """Keep the model's wording but drop parenthesized sample order IDs."""
    return re.sub(
        r"\s*\(\s*(?:e\.g\.|for example|example)[:, ]+[`*]*ORD-\d+[`*]*\s*\)",
        "",
        reply,
        flags=re.IGNORECASE,
    ).strip()


class AgentSession:
    """One ticket. Only completed customer-visible turns are persisted."""

    def __init__(
        self,
        agent: AgentGraph,
        history: PostgresHistoryRepository,
        customer_id: str,
        ticket_id: str,
    ):
        if not customer_id.strip() or not ticket_id.strip():
            raise ValueError("Customer and ticket IDs are required.")
        self.agent = agent
        self.history = history
        self.customer_id = customer_id
        self.ticket_id = ticket_id
        self.current_state: AgentState | None = None

    def _load_history(self, limit: int) -> list[BaseMessage]:
        turns = self.history.recent(self.customer_id, self.ticket_id, limit)
        history: list[BaseMessage] = []
        for question, reply in turns:
            # Older turns may contain malformed IDs that the model would repeat.
            history.append(HumanMessage(_LONG_ORDER_ID.sub("[invalid order number]", question)))
            cleaned = remove_order_examples(reply)
            if cleaned and len(cleaned) <= self.agent.settings.max_reply_chars:
                if not _LONG_ORDER_ID.search(cleaned):
                    history.append(AIMessage(cleaned))
        return history

    def send(
        self, message: str, *, order_id: str | None = None, config: RunnableConfig | None = None
    ) -> str:
        question = message.strip()
        if not question:
            raise ValueError("Enter a message.")

        limit = self.agent.settings.history_limit
        history = self._load_history(limit)
        state = AgentState(
            customer_id=self.customer_id,
            order_id=order_id,
            order=None,
            policy_evidence=[],
            history=history,
            question=question,
            messages=[],
        )
        result = self.agent.invoke(state, config=config) if config else self.agent.invoke(state)
        final = result["messages"][-1]
        if not isinstance(final, AIMessage) or final.tool_calls:
            raise ValueError("No final assistant message.")

        reply = remove_order_examples(final.text.rpartition("</think>")[-1])
        if not reply or "<think>" in reply:
            raise ValueError("No customer-facing reply.")
        if (
            len(reply) > self.agent.settings.max_reply_chars
            or final.response_metadata.get("done_reason") == "length"
        ):
            return "I couldn't complete that reply. Could you try again?"

        verified = result["order"]
        self.history.save(
            self.customer_id, self.ticket_id, question, reply,
            order_id=verified.order_id if verified else None,
        )

        # Publish only committed turns. Each turn has two customer-visible messages.
        completed = [*history, HumanMessage(question), AIMessage(reply)]
        self.current_state = AgentState(
            customer_id=self.customer_id,
            history=completed[-2 * limit :],
            question="",
            messages=[],
            order_id=result["order_id"],
            order=result["order"],
            policy_evidence=result["policy_evidence"],
        )
        return reply
