from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.engine import fileops
from app.models import Activity, Rule
from app.services import organiser
from tests.conftest import names


@pytest.fixture
def go(watched):
    def run(path: Path, manual=False):
        batch = organiser.new_id()
        result = organiser.execute(organiser.plan_file(path, watched, manual), "watch", batch)
        return result, batch

    return run


def file(folder: Path, name="a.pdf", text="data") -> Path:
    path = folder / name
    path.write_text(text)
    return path


def history() -> list[Activity]:
    with SessionLocal() as db:
        return list(db.scalars(select(Activity).order_by(Activity.id)))


def test_rename_then_move_then_undo(go, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    add_rule(
        actions=[{"type": "rename", "template": "new-{name}"}, {"type": "move", "to": str(out)}]
    )
    result, batch = go(file(inbox))
    assert result.done == 2
    assert names(out) == ["new-a.pdf"] and names(inbox) == []
    assert organiser.undo(batch_id=batch).done == 1
    assert names(inbox) == ["a.pdf"] and names(out) == []
    assert {a.status for a in history()} == {"undone"}


def test_later_rules_follow_the_file(go, add_rule, inbox, tmp_path):
    """v1 ran the second rule on a path that no longer existed."""
    add_rule(actions=[{"type": "rename", "template": "x-{name}"}], stop_on_match=False, priority=1)
    add_rule(
        [{"field": "name", "op": "starts_with", "value": "x-"}],
        [{"type": "move", "to": str(tmp_path / "out")}],
        priority=2,
    )
    result, _ = go(file(inbox))
    assert result.failed == 0 and names(tmp_path / "out") == ["x-a.pdf"]


def test_first_match_wins_and_priority_counts(go, add_rule, inbox, tmp_path):
    add_rule(actions=[{"type": "move", "to": str(tmp_path / "second")}], priority=20)
    add_rule(actions=[{"type": "move", "to": str(tmp_path / "first")}], priority=10)
    go(file(inbox))
    assert names(tmp_path / "first") == ["a.pdf"] and names(tmp_path / "second") == []


def test_leave_alone_protects_a_file(go, add_rule, inbox):
    add_rule(actions=[{"type": "ignore"}], priority=1)
    add_rule(actions=[{"type": "bin"}], priority=2)
    assert go(file(inbox))[0].done == 0
    assert names(inbox) == ["a.pdf"]


def test_bin_and_undo(go, add_rule, inbox):
    add_rule(actions=[{"type": "bin"}])
    _, batch = go(file(inbox, text="precious"))
    assert names(inbox) == []
    assert organiser.bin_summary()["files"] >= 1
    organiser.undo(batch_id=batch)
    assert (inbox / "a.pdf").read_text() == "precious"


def test_zip_and_undo(go, add_rule, inbox):
    add_rule(actions=[{"type": "zip"}])
    _, batch = go(file(inbox))
    assert names(inbox) == ["a.zip"]
    organiser.undo(batch_id=batch)
    assert names(inbox) == ["a.pdf"]


def test_copy_and_undo(go, add_rule, inbox, tmp_path):
    add_rule(actions=[{"type": "copy", "to": str(tmp_path / "backup")}])
    source = file(inbox)
    _, batch = go(source)
    assert names(tmp_path / "backup") == ["a.pdf"] and source.exists()
    organiser.undo(batch_id=batch)
    assert names(tmp_path / "backup") == [] and source.exists()


def test_undo_keeps_an_edited_copy(go, add_rule, inbox, tmp_path):
    add_rule(actions=[{"type": "copy", "to": str(tmp_path / "backup")}])
    _, batch = go(file(inbox))
    (tmp_path / "backup" / "a.pdf").write_text("my later edits")
    result = organiser.undo(batch_id=batch)
    assert (tmp_path / "backup" / "a.pdf").read_text() == "my later edits"
    assert result.messages and "kept" in result.messages[0]


def test_undo_does_not_overwrite(go, add_rule, inbox, tmp_path):
    add_rule(actions=[{"type": "move", "to": str(tmp_path / "out")}])
    _, batch = go(file(inbox, text="first"))
    file(inbox, text="second")
    organiser.undo(batch_id=batch)
    assert (inbox / "a.pdf").read_text() == "second"
    assert (inbox / "a (1).pdf").read_text() == "first"


def test_undo_explains_a_missing_file(go, add_rule, inbox, tmp_path):
    add_rule(actions=[{"type": "move", "to": str(tmp_path / "out")}])
    _, batch = go(file(inbox))
    (tmp_path / "out" / "a.pdf").unlink()
    result = organiser.undo(batch_id=batch)
    assert result.failed == 1 and "no longer" in (result.messages or [""])[0]


def test_an_undone_file_is_left_alone_until_asked(go, add_rule, inbox, tmp_path):
    add_rule(actions=[{"type": "move", "to": str(tmp_path / "out")}])
    _, batch = go(file(inbox))
    organiser.undo(batch_id=batch)
    assert go(inbox / "a.pdf")[0].done == 0
    assert go(inbox / "a.pdf", manual=True)[0].done == 1


def test_a_rename_rule_runs_once(go, add_rule, inbox):
    add_rule(actions=[{"type": "rename", "template": "{name}_x{ext}"}])
    go(file(inbox))
    assert go(inbox / "a_x.pdf")[0].done == 0
    assert names(inbox) == ["a_x.pdf"]


def test_rules_that_feed_each_other_stop(go, add_rule, inbox, tmp_path):
    other = tmp_path / "other"
    add_rule([{"field": "folder", "op": "contains", "value": "inbox"}],
             [{"type": "move", "to": str(other)}])  # fmt: skip
    add_rule([{"field": "folder", "op": "contains", "value": "other"}],
             [{"type": "move", "to": str(inbox)}])  # fmt: skip
    go(file(inbox))
    go(other / "a.pdf")
    assert go(inbox / "a.pdf")[0].done == 0


def test_a_rule_runs_again_after_it_changes(go, add_rule, inbox):
    rule = add_rule(actions=[{"type": "rename", "template": "{name}_x{ext}"}])
    go(file(inbox))
    with SessionLocal.begin() as db:
        db.get(Rule, rule.id).revision += 1
    assert go(inbox / "a_x.pdf")[0].done == 1


def test_moving_to_the_same_folder_does_nothing(go, add_rule, inbox):
    """v1 turned a.pdf into a(1).pdf here."""
    add_rule(actions=[{"type": "move", "to": str(inbox)}])
    assert go(file(inbox))[0].done == 0
    assert names(inbox) == ["a.pdf"]


def test_skip_on_clash(go, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    file(out, text="old")
    add_rule(actions=[{"type": "move", "to": str(out), "on_conflict": "skip"}])
    assert go(file(inbox))[0].done == 0
    assert (inbox / "a.pdf").exists() and (out / "a.pdf").read_text() == "old"


def test_a_file_that_changes_after_planning_is_not_touched(watched, add_rule, inbox):
    add_rule(actions=[{"type": "bin"}])
    path = file(inbox)
    plan = organiser.plan_file(path, watched)
    path.write_text("newer, longer content")
    assert organiser.execute(plan, "watch", "b").failed == 1
    assert path.exists()


def test_failures_are_recorded(go, add_rule, inbox, tmp_path, monkeypatch):
    add_rule(actions=[{"type": "move", "to": str(tmp_path / "out")}])

    def boom(*_):
        raise PermissionError(13, "denied")

    monkeypatch.setattr(fileops, "move", boom)
    assert go(file(inbox))[0].failed == 1
    row = history()[0]
    assert row.status == "failed" and "Permission" in (row.detail or "")
    assert (inbox / "a.pdf").exists()


def test_recovery_after_a_crash(inbox, tmp_path):
    there = file(tmp_path, "moved.pdf")
    base = {"run_id": "r", "batch_id": "b", "trigger": "watch", "action": "move", "size": 4}
    with SessionLocal.begin() as db:
        db.add(Activity(**base, src=str(inbox / "gone.pdf"), dst=str(there)))
        db.add(Activity(**base, src=str(file(inbox)), dst=str(tmp_path / "never.pdf")))
        other = file(tmp_path, "other.pdf", "someone else's file")
        db.add(Activity(**base, src=str(inbox / "gone2.pdf"), dst=str(other)))
    organiser.recover()
    assert [a.status for a in history()] == ["done", "failed", "failed"]


def test_emptying_uses_the_system_recycle_bin(go, add_rule, inbox, monkeypatch):
    sent = []

    def fake(path):
        sent.append(Path(path).read_text())
        Path(path).unlink()

    monkeypatch.setattr("send2trash.send2trash", fake)
    add_rule(actions=[{"type": "bin"}])
    _, batch = go(file(inbox, text="bye"))
    assert organiser.empty_bin(older_than_days=30).done == 0
    assert organiser.empty_bin().done == 1 and sent == ["bye"]
    assert history()[0].status == "expired"
    assert organiser.undo(batch_id=batch).done == 0
    assert str(settings.bin_dir) in (history()[0].bin_path or "")
