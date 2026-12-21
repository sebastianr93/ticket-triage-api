import sqlite3
from contextlib import closing
from decimal import Decimal

from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.schemas import Usage


def test_empty_usage() -> None:
    with TestClient(app) as client:
        assert client.get("/usage").json() == {
            "total": {
                "calls": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": "0",
            },
            "by_endpoint": {},
        }


def test_usage_after_restart() -> None:
    with TestClient(app):
        for cost in ("0.0001689", "0.0001689", "0.000000125"):
            db.record_call(
                endpoint="/tickets/classify",
                model="claude-haiku-5-5",
                usage=Usage(
                    input_tokens=569, output_tokens=224, cost_usd=Decimal(cost)
                ),
                latency_ms=3256,
                status=200,
                stop_reason="end_turn",
            )
        db.record_call(
            endpoint="/other",
            model="test",
            usage=Usage(input_tokens=1, output_tokens=2, cost_usd=Decimal("0.0000011")),
            latency_ms=10,
            status=200,
        )
        db.record_call(
            endpoint="/other", model="test", usage=None, latency_ms=30000, status=504
        )

    with TestClient(app) as client:
        result = client.get("/usage").json()
        assert client.get("/usage").json() == result
    assert result["total"] == {
        "calls": 5,
        "input_tokens": 1708,
        "output_tokens": 674,
        "cost_usd": "0.000339025",
    }
    assert result["by_endpoint"]["/tickets/classify"] == {
        "calls": 3,
        "input_tokens": 1707,
        "output_tokens": 672,
        "cost_usd": "0.000337925",
    }
    assert result["by_endpoint"]["/other"] == {
        "calls": 2,
        "input_tokens": 1,
        "output_tokens": 2,
        "cost_usd": "0.0000011",
    }


def test_persisted_fields() -> None:
    db.init_db()
    db.record_call(
        endpoint="/tickets/classify",
        model="test",
        usage=None,
        latency_ms=100,
        status=503,
    )
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        row = conn.execute("""
            SELECT created_at, endpoint, model, input_tokens, output_tokens,
                   cost_usd, latency_ms, status FROM api_calls
        """).fetchone()
    assert row[0]
    assert row[1:] == ("/tickets/classify", "test", None, None, None, 100, 503)
