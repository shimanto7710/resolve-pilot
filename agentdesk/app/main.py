from contextlib import asynccontextmanager

from fastapi import FastAPI

from setup_agent import setup_agent
from agentdesk.app.routes.chat import router as chat_router
from agentdesk.app.routes.customers import router as customers_router
from agentdesk.app.routes.tickets import router as tickets_router
from agentdesk.db.customers import PostgresCustomerRepository
from agentdesk.db.tickets import PostgresTicketRepository


@asynccontextmanager
async def lifespan(app: FastAPI):
    agent, history = setup_agent()

    app.state.agent = agent
    app.state.history = history
    app.state.customers = PostgresCustomerRepository(history.db)
    app.state.tickets = PostgresTicketRepository(history.db)

    yield


app = FastAPI(title="AgentDesk", lifespan=lifespan)
app.include_router(customers_router)
app.include_router(tickets_router)
app.include_router(chat_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}
