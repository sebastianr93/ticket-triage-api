from fastapi import FastAPI

app = FastAPI(title="ticket-triage-api")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
