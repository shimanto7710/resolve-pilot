from fastapi import APIRouter, HTTPException, Request, status
from psycopg import OperationalError

from resolvepilot.app.schemas import CreateCustomerRequest
from resolvepilot.db.customers import Customer, PostgresCustomerRepository

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=Customer)
def create_customer(body: CreateCustomerRequest, request: Request) -> Customer:
    repository: PostgresCustomerRepository = request.app.state.customers
    try:
        customer = repository.create(body.name, body.email)
    except OperationalError as exc:
        raise HTTPException(503, "Customer service temporarily unavailable.") from exc
    if customer is None:
        raise HTTPException(409, "Email already registered.")
    return customer
