import os
import sys
import tempfile
import time
from pathlib import Path

# Point everything at a throwaway home before the app is imported, so no test can reach
# the real Downloads folder or database.
_ROOT = Path(tempfile.mkdtemp(prefix="validflow-tests-")).resolve()
(_ROOT / "home" / "Downloads").mkdir(parents=True)
os.environ["HOME"] = os.environ["USERPROFILE"] = str(_ROOT / "home")
os.environ["VALIDFLOW_DATA_DIR"] = str(_ROOT / "data")
os.environ["XDG_DATA_HOME"] = str(_ROOT / "xdg")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app import runtime  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.db import Base, SessionLocal  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Rule, WatchedFolder  # noqa: E402

TOKEN = "test-token"


@pytest.fixture(autouse=True)
def clean_database():
    assert str(settings.data_dir).startswith(str(_ROOT))
    with SessionLocal.begin() as db:
        for table in Base.metadata.sorted_tables:
            db.execute(delete(table))
    yield


@pytest.fixture
def inbox(tmp_path: Path) -> Path:
    folder = tmp_path / "inbox"
    folder.mkdir()
    return folder


@pytest.fixture
def watched(inbox: Path) -> int:
    with SessionLocal.begin() as db:
        folder = WatchedFolder(path=str(inbox), recursive=False)
        db.add(folder)
        db.flush()
        return folder.id


@pytest.fixture
def add_rule():
    def add(items=None, actions=None, **extra) -> Rule:
        with SessionLocal.begin() as db:
            rule = Rule(
                name=extra.pop("name", "Rule"),
                conditions={"match": extra.pop("match", "all"), "items": items or []},
                actions=actions or [{"type": "bin"}],
                **extra,
            )
            db.add(rule)
            db.flush()
            return rule

    return add


@pytest.fixture
def client():
    """The API without the background watcher."""
    client = TestClient(create_app(TOKEN), base_url="http://127.0.0.1")
    client.headers["Authorization"] = f"Bearer {TOKEN}"
    return client


@pytest.fixture
def watcher(monkeypatch):
    """A real watcher on real file events, with short waits."""
    from app.services import store
    from app.services import watcher as module

    monkeypatch.setattr(module, "TICK_S", 0.05)
    monkeypatch.setattr(module, "FOLDER_CHECK_S", 0.3)
    store.set_setting("preferences", {"settle_seconds": 1})
    w = module.Watcher()
    monkeypatch.setattr(runtime, "watcher", w)
    w.start()
    yield w
    w.stop()


def until(check, timeout: float = 15.0):
    """Wait for `check()` to be truthy and return it."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if value := check():
            return value
        time.sleep(0.05)
    raise AssertionError("Timed out waiting")


def run_job(client, response) -> dict:
    assert response.status_code == 200, response.text
    job = response.json()

    def finished():
        state = client.get(f"/jobs/{job['id']}").json()
        return state if state["status"] != "running" else None

    done = until(finished)
    assert done["status"] == "done", done
    return done["result"]


def names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


IS_WINDOWS = sys.platform == "win32"
