import asyncio
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from httpx import TransportError
from langchain_core.callbacks import BaseCallbackHandler
from langgraph.errors import GraphRecursionError
from ollama import ResponseError
from psycopg import OperationalError

from resolvepilot.app.schemas import ChatRequest, ChatResponse
from resolvepilot.db.tickets import Ticket
from resolvepilot.new_agent.session import AgentSession

router = APIRouter(tags=["Chat"])
logger = logging.getLogger(__name__)


def active_ticket(body: ChatRequest, request: Request) -> Ticket:
    try:
        ticket = request.app.state.tickets.get(body.customer_id, body.ticket_id)
    except OperationalError as exc:
        raise HTTPException(503, "Chat temporarily unavailable.") from exc
    if ticket is None:
        raise HTTPException(404, "Ticket not found.")
    if ticket.status == "closed":
        raise HTTPException(409, "Ticket is closed.")
    return ticket


def send_message(request: Request, ticket: Ticket, message: str,
                 progress: BaseCallbackHandler | None = None) -> ChatResponse:
    state = request.app.state
    session = AgentSession(state.agent, state.history, ticket.customer_id, ticket.ticket_id)
    try:
        reply = session.send(
            message, order_id=ticket.order_id,
            config={"callbacks": [progress]} if progress else None,
        )
        if session.current_state is None:
            raise HTTPException(502, "The agent could not complete its reply.")
    except (OperationalError, TransportError, ConnectionError, TimeoutError, ResponseError) as exc:
        raise HTTPException(503, "Chat temporarily unavailable.") from exc
    except (ValueError, GraphRecursionError) as exc:
        raise HTTPException(502, "The agent could not complete its reply.") from exc
    return ChatResponse(ticket_id=ticket.ticket_id, reply=reply)


@router.post("/chat")
def chat(body: ChatRequest, request: Request, ticket: Ticket = Depends(active_ticket)) -> ChatResponse:
    return send_message(request, ticket, body.message)


class ChatProgress(BaseCallbackHandler):
    """Forward only public progress labels from this request's agent worker."""

    def __init__(self):
        self.loop = asyncio.get_running_loop()
        self.events: asyncio.Queue[ServerSentEvent] = asyncio.Queue()
        self.used_tool = False

    def emit(self, event: str, data):
        item = ServerSentEvent(event=event, data=data)
        self.loop.call_soon_threadsafe(self.events.put_nowait, item)

    def on_tool_start(self, serialized, input_str, **kwargs):
        name = serialized.get("name")
        self.used_tool = True
        if name == "lookup_order":
            self.emit("status", {"stage": "checking_order", "message": "Checking your order…"})
        elif name == "search_policy":
            self.emit("status", {"stage": "checking_policy", "message": "Checking store policies…"})

    def on_chat_model_start(self, serialized, messages, **kwargs):
        if self.used_tool:
            self.emit("status", {"stage": "reviewing", "message": "Reviewing the results…"})


@router.post("/chat/stream", response_class=EventSourceResponse)
async def stream_chat(
    body: ChatRequest, request: Request, ticket: Ticket = Depends(active_ticket)
) -> AsyncIterator[ServerSentEvent]:
    """Stream progress followed by one saved reply or a safe error."""
    progress = ChatProgress()

    def run():
        try:
            result = send_message(request, ticket, body.message, progress)
        except HTTPException as exc:
            progress.emit("error", {"code": exc.status_code, "message": exc.detail})
        except Exception:
            logger.exception("Chat stream failed")
            progress.emit("error", {"code": 500, "message": "Chat temporarily unavailable."})
        else:
            progress.emit("final", result.model_dump())

    yield ServerSentEvent(event="status", data={"stage": "analyzing", "message": "Analyzing your message…"})
    worker = asyncio.create_task(asyncio.to_thread(run))
    try:
        while True:
            event = await progress.events.get()
            yield event
            if event.event in ("final", "error"):
                break
    finally:
        worker.cancel()
