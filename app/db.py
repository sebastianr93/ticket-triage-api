import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path

from app.schemas import Usage, UsageResponse, UsageTotals

DB_PATH = Path("usage.sqlite3")


def init_db() -> None:
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS api_calls (
                id INTEGER PRIMARY KEY,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                endpoint TEXT NOT NULL,
                model TEXT NOT NULL,
                input_tokens INTEGER,
                output_tokens INTEGER,
                cache_write INTEGER,
                cache_read INTEGER,
                cost_usd TEXT,
                latency_ms INTEGER NOT NULL,
                status INTEGER NOT NULL,
                stop_reason TEXT
            )
        """)


def record_call(
    *,
    endpoint: str,
    model: str,
    usage: Usage | None,
    latency_ms: int,
    status: int,
    stop_reason: str | None = None,
    cache_write: int | None = None,
    cache_read: int | None = None,
) -> None:
    # NULL distingue el consumo desconocido de un consumo confirmado de cero.
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute(
            """
            INSERT INTO api_calls (
                endpoint, model, input_tokens, output_tokens, cache_write,
                cache_read, cost_usd, latency_ms, status, stop_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                endpoint,
                model,
                usage.input_tokens if usage else None,
                usage.output_tokens if usage else None,
                cache_write,
                cache_read,
                str(usage.cost_usd) if usage else None,
                latency_ms,
                status,
                stop_reason,
            ),
        )


def get_usage() -> UsageResponse:
    total = UsageTotals()
    by_endpoint: dict[str, UsageTotals] = {}
    # Agrupamos por importe para sumarlo con Decimal sin convertirlo a REAL.
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""
            SELECT endpoint, cost_usd, COUNT(*) AS calls,
                   COALESCE(SUM(input_tokens), 0) AS inputs,
                   COALESCE(SUM(output_tokens), 0) AS outputs
            FROM api_calls
            GROUP BY endpoint, cost_usd
        """)
        for row in rows:
            group = by_endpoint.setdefault(row["endpoint"], UsageTotals())
            for totals in (total, group):
                totals.calls += row["calls"]
                totals.input_tokens += row["inputs"]
                totals.output_tokens += row["outputs"]
                totals.cost_usd += Decimal(row["cost_usd"] or "0") * row["calls"]
    return UsageResponse(total=total, by_endpoint=by_endpoint)
