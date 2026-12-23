import re

from langchain_core.runnables import RunnableConfig
from langchain_core.messages import AIMessage
from langchain_core.tools import BaseTool
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition

from resolvepilot.new_agent.llm_service import LLMService

from .agent_state import AgentState


class AgentGraph:

    def __init__(
        self,
        llm: LLMService,
        tools: list[BaseTool],
    ):
        self.settings = llm.settings
        self.llm = llm
        self.tools = tools
        self.chain = llm.bind_tools(tools)
        self.graph = self.build_graph()

    def build_graph(self):
        builder = StateGraph(AgentState)

        builder.add_node("agent", self.call_model)
        builder.add_node("tools", ToolNode(self.tools))

        builder.add_edge(START, "agent")

        builder.add_conditional_edges(
            "agent",
            tools_condition,
            {
                "tools": "tools",
                "__end__": END,
            },
        )

        builder.add_edge("tools", "agent")

        return builder.compile()

    def invoke(self, state: AgentState, *, config: RunnableConfig | None = None):
        # A greeting alone does not reopen a previous issue.
        if re.fullmatch(
            r"(?:hi|hello|hey)(?: there)?(?:[,! ]+my name is [\w' -]+)?[. !]*",
            state["question"], re.IGNORECASE,
        ):
            response = self.llm.invoke(state["question"])
            return {**state, "messages": [response]}

        # Read only this turn. Never take a partial match from a longer ID.
        ids = {value.upper() for value in re.findall(
            r"(?<![\w-])ORD-[\w-]*", state["question"], re.IGNORECASE
        )}
        if state["order_id"]:
            ids.add(state["order_id"].strip().upper())

        if len(ids) > 1:
            return {**state, "order_id": None, "messages": [
                AIMessage("Which single order would you like me to check?")
            ]}

        order_id = next(iter(ids), None)
        if order_id and not re.fullmatch(r"ORD-[0-9]{4}", order_id):
            return {**state, "order_id": None, "messages": [
                AIMessage("That order number looks invalid. Could you check the number and send ORD- followed by exactly four digits?")
            ]}
        return self.graph.invoke({**state, "order_id": order_id}, config=config)

    def call_model(self, state: AgentState) -> dict:
        response = self.chain.invoke({
            "history": state["history"],
            "question": state["question"],
            "tool_messages": state["messages"],
        })
        return {"messages": [response]}
