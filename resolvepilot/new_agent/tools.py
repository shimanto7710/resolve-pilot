from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool, tool
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command

from resolvepilot.db.orders import LookupStatus, PostgresOrderRepository
from resolvepilot.rag import PolicyRAG

from .agent_state import VerifiedOrder


def _tool_result(runtime: ToolRuntime, content: str, **updates: object) -> Command:
    message = ToolMessage(content=content, tool_call_id=runtime.tool_call_id)
    return Command(update={"messages": [message], **updates})


def build_tools(repository: PostgresOrderRepository, rag: PolicyRAG) -> list[BaseTool]:
    @tool
    def lookup_order(runtime: ToolRuntime) -> Command:
        """Retrieve verified order information for the current customer."""
        order_id = runtime.state["order_id"]
        if not order_id:
            return _tool_result(runtime, "Order number is required.")

        result = repository.lookup(runtime.state["customer_id"], order_id)
        if result.status == LookupStatus.UNAVAILABLE:
            return _tool_result(runtime, "Order unavailable for this customer.")
        if result.status != LookupStatus.FOUND or result.facts is None:
            return _tool_result(runtime, "Customer authentication required.")

        order = VerifiedOrder(order_id=order_id, facts=result.facts)
        return _tool_result(runtime, order.model_dump_json(), order=order)

    @tool
    def search_policy(query: str, runtime: ToolRuntime) -> Command:
        """Search company policies for delivery delays, refunds,
        returns, damaged products and account-related questions."""
        documents = [doc for doc, _ in rag.search(query)]
        evidence = "\n\n".join(
            f"[{doc.metadata['chunk_id']}] {doc.page_content}" for doc in documents
        )
        return _tool_result(
            runtime,
            evidence or "No relevant company policy was found.",
            policy_evidence=documents,
        )

    return [lookup_order, search_policy]
