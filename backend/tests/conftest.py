import os
from collections.abc import Iterator
from pathlib import Path

import pytest

os.environ["SUBFEED_START_SCHEDULER"] = "false"
os.environ["SUBFEED_SECRET_BACKEND"] = "file"
os.environ["SUBFEED_ALLOWED_HOSTS"] = '["testserver", "localhost", "127.0.0.1"]'
os.environ["SUBFEED_DISABLE_APP_TOKEN"] = "true"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import migrate  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import make_engine, session_factory, set_engine  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("SUBFEED_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SUBFEED_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    get_settings.cache_clear()
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    migrate.upgrade(engine)
    set_engine(engine)
    yield
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture
def db() -> Iterator[Session]:
    with session_factory()() as session:
        yield session


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
