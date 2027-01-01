"""An upgrade must keep v1 rules and history, and must leave v1's own table alone."""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.migrate import convert_legacy_rule
from app.schemas import RuleIn

V1 = """
CREATE TABLE error_logs (id INTEGER NOT NULL PRIMARY KEY, error_name VARCHAR(255) NOT NULL,
  message TEXT, category VARCHAR(11), file_path VARCHAR(1024), line_number INTEGER,
  stack_trace TEXT, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL);
CREATE TABLE rules (id INTEGER NOT NULL PRIMARY KEY, name VARCHAR NOT NULL,
  priority INTEGER NOT NULL, enabled BOOLEAN NOT NULL, stop_on_match BOOLEAN NOT NULL,
  conditions JSON NOT NULL, actions JSON NOT NULL);
"""


def condition(**over):
    keys = ("extensions", "name_regex", "contains_text", "size_min_kb", "size_max_kb",
            "source_contains")  # fmt: skip
    return {k: None for k in keys} | {"extensions": []} | over


@pytest.fixture
def v1(tmp_path):
    path = tmp_path / "db" / "validflow.db"
    path.parent.mkdir()
    db = sqlite3.connect(path)
    db.executescript(V1)
    rules = [
        (1, "Invoices", 5, 1, 0,
         condition(extensions=[".PDF", ""], name_regex="(Invoice|Receipt)", size_min_kb=1,
                   contains_text="Total", source_contains="Downloads", size_max_kb=900),
         {"move_to": str(tmp_path / "out"), "rename_template": "{name}_{date}{ext}"}),
        (2, "Trash", 100, 0, 1, condition(extensions=["tmp"]), {"delete": True}),
    ]  # fmt: skip
    for r in rules:
        db.execute("INSERT INTO rules VALUES (?,?,?,?,?,?,?)",
                   (*r[:5], json.dumps(r[5]), json.dumps(r[6])))  # fmt: skip
    db.execute("INSERT INTO error_logs (error_name, category) VALUES ('MoveFailed', 'SYSTEM')")
    db.commit()
    db.close()
    return path


def upgrade(data_dir: Path) -> dict:
    """Start the real app in a new process on the given data."""
    code = """
import json
from fastapi.testclient import TestClient
from app.main import create_app
c = TestClient(create_app("t"), base_url="http://127.0.0.1", headers={"Authorization": "Bearer t"})
print(json.dumps({k: c.get("/" + k).json() for k in ("rules", "folders", "errors", "state")}))
"""
    env = os.environ | {"VALIDFLOW_DATA_DIR": str(data_dir)}
    root = Path(__file__).parents[1]
    done = subprocess.run(
        [sys.executable, "-c", code], env=env, cwd=root, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


def test_upgrade(v1, tmp_path):
    def legacy_rows():
        db = sqlite3.connect(v1)
        rows = db.execute("SELECT * FROM rules ORDER BY id").fetchall()
        db.close()
        return rows

    before = legacy_rows()
    for attempt in range(2):  # a second start must not import twice
        got = upgrade(tmp_path)
        first, second = got["rules"]
        assert (first["name"], first["priority"], first["enabled"], first["stop_on_match"]) == (
            "Invoices", 5, True, False,
        ), attempt  # fmt: skip
        assert first["conditions"]["items"] == [
            {"field": "extension", "op": "in", "value": ["pdf"]},
            {"field": "name", "op": "matches", "value": "(Invoice|Receipt)",
             "case_sensitive": True},
            {"field": "content", "op": "contains", "value": "Total", "case_sensitive": True},
            {"field": "folder", "op": "contains", "value": "Downloads", "case_sensitive": True},
            {"field": "size", "op": "at_least", "value": 1.0},
            {"field": "size", "op": "at_most", "value": 900.0},
        ]  # fmt: skip
        assert [a["type"] for a in first["actions"]] == ["rename", "move"]
        assert second["enabled"] is False and second["actions"] == [{"type": "bin"}]
        assert [e["title"] for e in got["errors"]] == ["MoveFailed"]
        assert got["folders"][0]["recursive"] is True  # v1 always watched subfolders
        assert got["state"]["upgraded_from_v1"] is True
    assert legacy_rows() == before
    assert (v1.parent / "validflow.before-v2.db").exists()


def test_fresh_install_starts(tmp_path):
    """v1 crashed here, because nothing created the database folder."""
    got = upgrade(tmp_path / "brand" / "new")
    assert got["rules"] == [] and len(got["folders"]) == 1
    assert got["folders"][0]["recursive"] is False
    assert got["state"]["upgraded_from_v1"] is False


def test_rule_without_a_real_action_protects_files():
    conditions, actions = convert_legacy_rule(condition(), {"rename_template": "{name}{ext}"})
    assert actions == [{"type": "ignore"}] and conditions["items"] == []


def test_converted_rules_can_be_edited():
    conditions, actions = convert_legacy_rule(
        condition(extensions=["pdf"], name_regex="x", size_max_kb=3),
        {"move_to": str(Path.home()), "rename_template": "{name}_{date}{ext}"},
    )
    RuleIn(name="x", conditions=conditions, actions=actions)
