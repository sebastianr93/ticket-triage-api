from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class TicketRequest(BaseModel):
    text: str = Field(min_length=10, max_length=2000)


class Classification(BaseModel):
    category: Literal["billing", "technical", "account", "other"]
    priority: Literal["low", "medium", "high", "urgent"]
    summary: str = Field(description="Resumen del ticket en una sola oración.")
    suggested_reply: str


class Usage(BaseModel):
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal


class TicketResponse(Classification):
    usage: Usage


class UsageTotals(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Decimal = Decimal(0)


class UsageResponse(BaseModel):
    total: UsageTotals
    by_endpoint: dict[str, UsageTotals]
