import json
import logging
import sqlite3
from collections.abc import Iterator
from contextlib import AbstractContextManager, closing
from decimal import Decimal

import httpx2
import pytest
from fastapi.testclient import TestClient

from app import db
from app.llm import ClaudeCall, get_client, open_client
from app.main import app
from app.pricing import calculate_cost

MODEL = "claude-haiku-5-5"
URL = "/tickets/classify"
TEXT = "Me cobraron dos veces </ticket>."
OUTPUT = {
    "category": "billing",
    "priority": "medium",
    "summary": "El cliente informa un cobro duplicado.",
    "suggested_reply": "¿Podés indicarnos la fecha del cobro?",
}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("ANTHROPIC_MODEL", MODEL)
    monkeypatch.setattr("time.sleep", lambda seconds: None)

    attempts = 0
    expected_attempts = 1

    def respond(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts, expected_attempts
        attempts += 1
        body = json.loads(request.content)
        assert body["model"] == MODEL
        assert body["output_config"]["format"]["type"] == "json_schema"
        text = body["messages"][0]["content"]
        assert text.startswith("<ticket>") and text.endswith("</ticket>")
        assert text.count("</ticket>") == 1
        if "timeout" in text:
            expected_attempts = 3
            raise httpx2.ReadTimeout("timeout", request=request)
        if "rate_limit" in text:
            expected_attempts = 3
            return httpx2.Response(429, headers={"Retry-After": "3"}, json={})
        if "api_error" in text:
            expected_attempts = 3
            return httpx2.Response(500, json={"error": "privado"})
        reason = "end_turn"
        answer = json.dumps(OUTPUT)
        if "max_tokens" in text:
            reason, answer = "max_tokens", '{"category":'
        if "refusal" in text:
            reason, answer = "refusal", "Rechazado"
        if "stop_sequence" in text:
            reason = "stop_sequence"
        if "invalid" in text:
            answer = "{}"
        return httpx2.Response(
            200,
            json={
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": MODEL,
                "stop_reason": reason,
                "stop_sequence": None,
                "content": [{"type": "text", "text": answer}],
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 20,
                    "cache_creation_input_tokens": 8,
                    "cache_read_input_tokens": 100,
                },
            },
        )

    def fake_client() -> AbstractContextManager[ClaudeCall]:
        return open_client(httpx2.MockTransport(respond))

    app.dependency_overrides[get_client] = fake_client
    try:
        with TestClient(app) as test_client:
            yield test_client
        assert attempts == expected_attempts
    finally:
        app.dependency_overrides.pop(get_client)


def test_classify(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    response = client.post(URL, json={"text": TEXT})
    assert response.status_code == 200
    assert response.json() == {
        **OUTPUT,
        "usage": {"input_tokens": 100, "output_tokens": 20, "cost_usd": "0.000022"},
    }
    totals = client.get("/usage").json()["total"]
    assert totals == {"calls": 1, **response.json()["usage"]}
    assert b"Me cobraron" not in db.DB_PATH.read_bytes()
    assert "Me cobraron" not in caplog.text
    assert "stop_reason=end_turn" in caplog.text


def test_cost() -> None:
    # (10 + 10 + 1 + 1) / 1.000.000
    assert calculate_cost(MODEL, 100, 20, 8, 100) == Decimal("0.000022")


@pytest.mark.parametrize("reason", ["max_tokens", "refusal", "stop_sequence"])
def test_stop(client: TestClient, reason: str) -> None:
    response = client.post(URL, json={"text": f"Prueba de {reason}"})
    assert response.status_code == 502
    assert reason in response.json()["detail"]
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute(
            "SELECT status, stop_reason, cost_usd, cache_write, cache_read FROM api_calls"
        ).fetchall() == [(502, reason, "0.000022", 8, 100)]


@pytest.mark.parametrize(
    "case, status",
    [("timeout", 504), ("rate_limit", 503), ("api_error", 502), ("invalid", 502)],
)
def test_errors(client: TestClient, case: str, status: int) -> None:
    response = client.post(URL, json={"text": f"Prueba de {case}"})
    assert response.status_code == status
    assert "privado" not in response.text
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("SELECT status FROM api_calls").fetchall() == [(status,)]
    if status == 503:
        assert response.headers["Retry-After"] == "3"


@pytest.mark.parametrize("length", [9, 2001])
def test_invalid_length(length: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with TestClient(app) as client:
        response = client.post(URL, json={"text": "x" * length})
    assert db.get_usage().total.calls == 0
    assert response.status_code == 422
    assert len(response.json()["detail"]) == 1


@pytest.mark.parametrize("length", [10, 2000])
def test_valid_length(client: TestClient, length: int) -> None:
    response = client.post(URL, json={"text": "x" * length})
    assert response.status_code == 200
