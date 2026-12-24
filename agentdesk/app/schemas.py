from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")]


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ChatRequest(RequestBody):
    customer_id: Identifier
    ticket_id: Identifier
    message: str = Field(min_length=1, max_length=2000, pattern=r"^[^\x00]+$")


class ChatResponse(BaseModel):
    ticket_id: str
    reply: str


class CreateTicketRequest(RequestBody):
    customer_id: Identifier


class CreateCustomerRequest(RequestBody):
    name: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")
    email: EmailStr
