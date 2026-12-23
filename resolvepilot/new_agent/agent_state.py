from langchain_core.messages import BaseMessage
from langgraph.graph import MessagesState
from langchain_core.documents import Document
from pydantic import BaseModel

from resolvepilot.db.orders import OrderFacts


class VerifiedOrder(BaseModel, frozen=True):
    order_id: str
    facts: OrderFacts


class AgentState(MessagesState):
    customer_id: str
    history: list[BaseMessage]
    question: str
    order_id: str | None
    order: VerifiedOrder | None
    policy_evidence: list[Document]
