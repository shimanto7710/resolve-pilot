from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import BaseTool
from langchain_ollama import ChatOllama

from .agent_settings import AgentSettings


class LLMService:

    def __init__(self, settings: AgentSettings):
        self.settings = settings

        system_prompt = settings.system_prompt_path.read_text(encoding="utf-8").strip()
        if not system_prompt:
            raise ValueError("The agent system prompt is empty.")

        if not settings.reasoning and settings.model.startswith("qwen3"):
            system_prompt += "\n/no_think"

        self.prompt_template = ChatPromptTemplate.from_messages([
            ("system", "{system_prompt}"),
            MessagesPlaceholder("history", optional=True),
            ("human", "{question}"),
            MessagesPlaceholder("tool_messages", optional=True),
        ]).partial(system_prompt=system_prompt)

        self.model = ChatOllama(
            model=settings.model,
            base_url=settings.base_url,
            temperature=settings.temperature,
            num_ctx=settings.context_size,
            num_predict=settings.max_output_tokens,
            reasoning=settings.reasoning,
            client_kwargs={"timeout": settings.timeout_seconds},
        )

    def invoke(self, question: str, history: list[BaseMessage] | None = None) -> AIMessage:
        messages = self.prompt_template.invoke({
            "history": history or [], "question": question,
        }).to_messages()
        return self.model.invoke(messages)

    def bind_tools(self, tools: list[BaseTool]):
        return self.prompt_template | self.model.bind_tools(tools)
