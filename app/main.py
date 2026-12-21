from collections.abc import AsyncGenerator
from contextlib import AbstractContextManager, asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI

from app import db
from app.llm import ClaudeCall, classify, get_client
from app.schemas import TicketRequest, TicketResponse, UsageResponse


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    db.init_db()
    yield


app = FastAPI(title="ticket-triage-api", lifespan=lifespan)
CLASSIFY_PATH = "/tickets/classify"


@app.get("/usage")
def usage() -> UsageResponse:
    return db.get_usage()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post(CLASSIFY_PATH)
def classify_ticket(
    ticket: TicketRequest,
    client: Annotated[AbstractContextManager[ClaudeCall], Depends(get_client)],
) -> TicketResponse:
    with client as call:
        return classify(ticket.text, call, CLASSIFY_PATH)
