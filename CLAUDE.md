# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

FastAPI service that classifies support tickets with Claude, suggests a reply for human review (it never sends anything to the customer), and records token usage and cost per classification in SQLite.

## Commands

Uses `uv` with Python 3.13.

```bash
uv sync --locked
uv run pytest
uv run pytest tests/test_classify.py::test_errors -k timeout   # single test / single parametrized case
uv run ruff check .
uv run --with uvicorn uvicorn app.main:app --reload
```

- Uvicorn is deliberately not a project dependency; it is supplied with `--with`.
- The app reads `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` from the process environment only. It does **not** load `.env`.
- Tests need no key or network. A real `POST /tickets/classify` with valid text spends API credits; `/health`, `/usage` and 422 responses don't.
- `usage.sqlite3` is resolved relative to the working directory, so run the server from the project root. It holds the user's accumulated usage data: don't delete it.

## Architecture

Request flow for `POST /tickets/classify`: `main.py` validates the body, `get_client` (dependency) returns an *unentered* context manager, and the route enters it and calls `llm.classify`, which records the call through `db.record_call`.

- **Deferred configuration**: `Settings()` is built inside `open_client`, not at import or in dependency resolution. This is why `/health`, `/usage` and 422s work without credentials. Keep it lazy.
- **Metrics come from an HTTP hook, not the parsed message**: `ClaudeCall.capture_metrics` is an httpx2 response hook that stores usage and `stop_reason` before `messages.parse` runs, because `parse` can raise on truncated JSON and the consumption would be lost. `classify` relies on this to report the stop reason on failures.
- **One row per classification that reaches the SDK**: the `finally` in `classify` logs and records successes and failures alike; SDK retries (max 2) count as a single row. 422s and configuration errors are not recorded. Unknown usage is stored as `NULL`, distinct from a confirmed zero.
- **Error mapping**: missing key or unpriced model → 500; timeout → 504; rate limit → 503 (forwarding `Retry-After`); any other provider error, invalid output, or stop reason other than `end_turn` → 502. Provider error bodies are not exposed.
- **Money is `Decimal` end to end**: stored as `TEXT` and serialized as a JSON string. `get_usage` groups by endpoint and cost, then multiplies and sums in Python, so SQLite never converts costs to floats. Don't use `SUM(cost_usd)`.
- **Changing model**: add its rates to `PRICES` in `app/pricing.py` first (otherwise 500) and confirm it supports structured output. Rates only cover prompts up to 100,000 tokens.
- **Schemas**: `Classification` is the structured-output format sent to Claude; `TicketResponse` extends it with backend-computed usage. Fields the model shouldn't generate belong in `TicketResponse`.
- **Privacy**: ticket text is HTML-escaped inside `<ticket>` and treated as data; it must not reach the logs or the database (a test checks this).
- The table is created with `CREATE TABLE IF NOT EXISTS` at startup and there are no migrations, so column changes won't apply to an existing `usage.sqlite3`.
- Routes and SDK/SQLite access are synchronous on purpose (FastAPI runs them in its thread pool).

## Tests

- `conftest.py` points `db.DB_PATH` at a temporary file for every test. Reference it as `db.DB_PATH`; importing the name directly bypasses the patch.
- The `client` fixture in `test_classify.py` runs the real SDK over `httpx2.MockTransport` (`httpx2`, not `httpx`). The mock picks its scenario from substrings in the ticket text (`timeout`, `rate_limit`, `api_error`, `max_tokens`, `refusal`, `stop_sequence`, `invalid`). On teardown it asserts the number of HTTP attempts, so each test using it must make exactly one classification.

## Conventions

README, code comments, the system prompt and API error messages are in Spanish (rioplatense, voseo). The README documents the HTTP contract and design decisions in detail; keep it in sync when either changes.
