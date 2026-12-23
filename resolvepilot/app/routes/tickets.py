from fastapi import APIRouter, HTTPException, Request, status
from psycopg import OperationalError

from resolvepilot.app.schemas import CreateTicketRequest
from resolvepilot.db.tickets import PostgresTicketRepository, Ticket

router = APIRouter(prefix="/tickets", tags=["Tickets"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=Ticket)
def create_ticket(body: CreateTicketRequest, request: Request) -> Ticket:
    """Open a ticket for an existing demo customer."""
    repository: PostgresTicketRepository = request.app.state.tickets
    try:
        ticket = repository.create(body.customer_id)
    except OperationalError as exc:
        raise HTTPException(503, "Ticket service temporarily unavailable.") from exc
    if ticket is None:
        raise HTTPException(404, "Customer not found.")
    return ticket
