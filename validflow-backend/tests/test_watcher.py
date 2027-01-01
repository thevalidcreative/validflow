import time
from datetime import time as clock

from app.core.db import SessionLocal
from app.models import WatchedFolder
from app.services import organiser
from app.services.watcher import Watcher, in_quiet_hours
from tests.conftest import names, until

MOVE_PDF = [{"field": "extension", "op": "in", "value": ["pdf"]}]


def moves(out):
    return [{"type": "move", "to": str(out)}]


def test_new_file(watched, watcher, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    add_rule(MOVE_PDF, moves(out))
    (inbox / "a.pdf").write_text("x")
    until(lambda: names(out) == ["a.pdf"])


def test_browser_download(watched, watcher, add_rule, inbox, tmp_path):
    """Browsers rename when done. v1 only noticed files that were created."""
    out = tmp_path / "out"
    add_rule(MOVE_PDF, moves(out))
    part = inbox / "a.pdf.crdownload"
    part.write_text("half")
    time.sleep(1.5)
    assert names(inbox) == ["a.pdf.crdownload"]
    part.rename(inbox / "a.pdf")
    until(lambda: names(out) == ["a.pdf"])


def test_firefox_placeholder(watched, watcher, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    add_rule([], moves(out))
    (inbox / "a.pdf").write_text("")
    (inbox / "a.pdf.part").write_text("half")
    time.sleep(1.5)
    assert names(inbox) == ["a.pdf", "a.pdf.part"]
    (inbox / "a.pdf.part").replace(inbox / "a.pdf")
    until(lambda: names(out) == ["a.pdf"])
    assert (out / "a.pdf").read_text() == "half"


def test_growing_file_is_left_until_it_stops(watched, watcher, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    add_rule([], moves(out))
    with open(inbox / "big.bin", "w") as f:
        for _ in range(12):
            f.write("x" * 1000)
            f.flush()
            assert names(out) == []
            time.sleep(0.2)
    until(lambda: names(out) == ["big.bin"])
    assert (out / "big.bin").stat().st_size == 12000


def test_rename_in_place_does_not_loop(watched, watcher, add_rule, inbox):
    add_rule([], [{"type": "rename", "template": "{name}_x{ext}"}])
    (inbox / "a.pdf").write_text("x")
    until(lambda: names(inbox) == ["a_x.pdf"])
    time.sleep(2.5)
    assert names(inbox) == ["a_x.pdf"]


def test_undo_is_not_reversed_by_the_watcher(watched, watcher, add_rule, inbox, tmp_path):
    from sqlalchemy import select

    from app.models import Activity

    out = tmp_path / "out"
    add_rule([], moves(out))
    (inbox / "a.pdf").write_text("x")
    until(lambda: names(out) == ["a.pdf"])

    def finished():
        with SessionLocal() as db:
            return db.scalar(select(Activity.run_id).where(Activity.status == "done"))

    run_id = until(finished)
    watcher.pause(None)
    organiser.undo(run_id=run_id)
    time.sleep(1)
    assert watcher.state()["waiting_count"] == 0  # a file put back isn't a new one
    watcher.resume()
    time.sleep(2.5)
    assert names(inbox) == ["a.pdf"]


def test_paused_files_wait_and_then_run(watched, watcher, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    add_rule([], moves(out))
    watcher.pause(None)
    (inbox / "a.pdf").write_text("x")
    until(lambda: watcher.state()["waiting_count"] == 1)
    time.sleep(1.5)
    assert names(out) == []
    watcher.resume()
    until(lambda: names(out) == ["a.pdf"])


def test_files_waiting_at_exit_are_kept(watched, watcher, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    add_rule([], moves(out))
    watcher.pause(None)
    (inbox / "a.pdf").write_text("x")
    until(lambda: watcher.state()["waiting_count"] == 1)
    watcher.stop()
    watcher.resume()
    again = Watcher()
    again.start()
    try:
        until(lambda: names(out) == ["a.pdf"])
    finally:
        again.stop()


def test_subfolders_only_when_asked(watched, watcher, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    add_rule([], moves(out))
    (inbox / "sub").mkdir()
    (inbox / "sub" / "a.pdf").write_text("x")
    time.sleep(1.6)
    assert names(out) == []
    with SessionLocal.begin() as db:
        db.get(WatchedFolder, watched).recursive = True
    watcher.reload()
    time.sleep(0.8)
    (inbox / "sub" / "b.pdf").write_text("x")
    until(lambda: names(out) == ["b.pdf"])


def test_regular_check_finds_existing_files(watched, watcher, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    add_rule([], moves(out))
    watcher.pause(None)
    (inbox / "old.pdf").write_text("x")
    watcher._queue.clear()
    with SessionLocal.begin() as db:
        db.get(WatchedFolder, watched).sweep_minutes = 60
    watcher.reload()
    watcher.resume()
    until(lambda: names(out) == ["old.pdf"])


def test_folder_that_appears_later(tmp_path, watcher, add_rule):
    late, out = tmp_path / "usb", tmp_path / "out"
    add_rule([], moves(out))
    with SessionLocal.begin() as db:
        db.add(WatchedFolder(path=str(late)))
    watcher.reload()
    until(lambda: watcher.state()["folder_problems"])
    late.mkdir()
    until(lambda: not watcher.state()["folder_problems"])
    (late / "a.pdf").write_text("x")
    until(lambda: names(out) == ["a.pdf"])


def test_projects_and_hidden_files_are_left_alone(watched, watcher, add_rule, inbox, tmp_path):
    out = tmp_path / "out"
    add_rule([], moves(out))
    with SessionLocal.begin() as db:
        db.get(WatchedFolder, watched).recursive = True
    (inbox / "repo" / ".git").mkdir(parents=True)
    watcher.reload()
    time.sleep(0.8)
    (inbox / "repo" / "main.py").write_text("x")
    (inbox / ".secret").write_text("x")
    (inbox / "ok.txt").write_text("x")
    until(lambda: names(out) == ["ok.txt"])
    time.sleep(1)
    assert names(out) == ["ok.txt"]


def test_changing_a_folder_leaves_no_gap(watched, watcher, add_rule, inbox, tmp_path, monkeypatch):
    """Stopping an observer is slow on Windows. Files that arrive meanwhile still count."""
    out = tmp_path / "out"
    add_rule([], moves(out))
    _, old = watcher._observers[watched]
    stop = old.stop

    def slow_stop():
        stop()
        (inbox / "during.txt").write_text("x")
        time.sleep(0.5)

    monkeypatch.setattr(old, "stop", slow_stop)
    with SessionLocal.begin() as db:
        db.get(WatchedFolder, watched).recursive = True
    watcher.reload()
    until(lambda: names(out) == ["during.txt"])


def test_quiet_hours():
    assert in_quiet_hours(clock(23), "22:00", "07:00")
    assert in_quiet_hours(clock(3), "22:00", "07:00")
    assert not in_quiet_hours(clock(7), "22:00", "07:00")
    assert in_quiet_hours(clock(10), "09:00", "17:00")
    assert not in_quiet_hours(clock(18), "09:00", "17:00")
