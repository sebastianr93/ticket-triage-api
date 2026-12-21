from pathlib import Path

import pytest

from app import db


@pytest.fixture(autouse=True)
def temporary_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "usage.sqlite3")
