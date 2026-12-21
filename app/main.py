from contextlib import AbstractContextManager
from typing import Annotated

from fastapi import Depends, FastAPI

from app.llm import ClaudeCall, classify, get_client
from app.schemas import TicketRequest, TicketResponse

app = FastAPI(title="ticket-triage-api")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/tickets/classify")
def classify_ticket(
    ticket: TicketRequest,
    client: Annotated[AbstractContextManager[ClaudeCall], Depends(get_client)],
) -> TicketResponse:
    with client as call:
        return classify(ticket.text, call)
