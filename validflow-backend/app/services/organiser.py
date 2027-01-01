"""Carry out plans, record them, and undo them. All disk changes go through here."""

import logging
import os
import threading
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.engine import fileops
from app.engine.fileops import FileOpError, Signature, signature
from app.engine.info import FileInfo
from app.engine.planner import ALL_RULES, Plan, Step, make_plan
from app.models import Activity, FileMark, Rule, utcnow
from app.services.store import explain, record_error

log = logging.getLogger(__name__)

# One file operation at a time, whoever asked for it.
disk_lock = threading.RLock()


def new_id() -> str:
    return uuid.uuid4().hex


@dataclass
class Outcome:
    done: int = 0
    failed: int = 0
    messages: list[str] | None = None


# --- marks -----------------------------------------------------------------


def marks_for(db: Session, path: Path, sig: Signature) -> set[str]:
    mark = db.get(FileMark, str(path))
    if mark and mark.size == sig.size and mark.mtime_ns == sig.mtime_ns:
        return set(mark.rules)
    return set()


def set_aside(paths: list[str]) -> set[str]:
    """The files among these that someone put back, which the watcher leaves alone."""
    if not paths:
        return set()
    with SessionLocal() as db:
        found = set()
        for raw in paths:
            try:
                if ALL_RULES in marks_for(db, Path(raw), signature(Path(raw))):
                    found.add(raw)
            except OSError:
                continue
        return found


def _set_mark(path: Path, rules: set[str], old: Path | None = None) -> None:
    try:
        sig = signature(path)
    except OSError:
        return
    with SessionLocal.begin() as db:
        if old and old != path and (stale := db.get(FileMark, str(old))):
            db.delete(stale)
        db.merge(
            FileMark(path=str(path), size=sig.size, mtime_ns=sig.mtime_ns, rules=sorted(rules))
        )


# --- rules -----------------------------------------------------------------


def rules_for(db: Session, folder_id: int | None) -> list[Rule]:
    rules = db.scalars(
        select(Rule).where(Rule.enabled.is_(True)).order_by(Rule.priority, Rule.id)
    ).all()
    return [r for r in rules if r.folder_ids is None or folder_id in r.folder_ids]


def plan_file(
    path: Path, folder_id: int | None, manual: bool = False, taken: set[str] | None = None
) -> Plan:
    info = FileInfo.read(path)
    with SessionLocal() as db:
        done = marks_for(db, path, info.sig)
        if manual:
            done.discard(ALL_RULES)  # asking again after an undo is a clear request
        return make_plan(info, rules_for(db, folder_id), done, taken)


# --- doing -----------------------------------------------------------------


def _bin_slot(name: str) -> Path:
    return settings.bin_dir / date.today().isoformat() / new_id()[:12] / name


def _journalled(row: Activity, act: Callable[[Activity], None]) -> Activity:
    """Record the intent, do it, record the result. Survives a crash at any point."""
    with SessionLocal.begin() as db:
        db.add(row)
    try:
        act(row)
        row.status = "done"
    except Exception as e:  # whatever went wrong, the record must say so
        row.status, row.detail = "failed", explain(e)
        record_error(f"{row.action.capitalize()} failed", row.detail, row.src)
    with SessionLocal.begin() as db:
        db.merge(row)
    return row


def _act(row: Activity) -> None:
    src = Path(row.src)
    final: Path | None
    match row.action:
        case "move" | "rename":
            final = fileops.move(src, Path(row.dst or ""))
        case "copy":
            final = fileops.copy(src, Path(row.dst or ""))
        case "bin":
            row.bin_path = str(fileops.move(src, Path(row.bin_path or "")))
            return
        case "zip":
            final = fileops.zip_file(src, Path(row.dst or ""))
            try:
                row.bin_path = str(fileops.move(src, Path(row.bin_path or "")))
            except BaseException:
                final.unlink(missing_ok=True)
                raise
        case _:
            raise FileOpError(f"Unknown action {row.action}")
    row.dst = str(final)
    sig = signature(final)
    row.dst_size, row.dst_mtime_ns = sig.size, sig.mtime_ns


def _row(step: Step, src: Path, run_id: str, batch_id: str, trigger: str) -> Activity:
    return Activity(
        run_id=run_id,
        batch_id=batch_id,
        trigger=trigger,
        rule_id=step.rule_id,
        rule_name=step.rule_name,
        action=step.action,
        src=str(src),
        dst=str(step.dst) if step.dst else None,
        bin_path=str(_bin_slot(src.name)) if step.action in ("bin", "zip") else None,
        size=src.stat().st_size if src.exists() else 0,
    )


def execute(plan: Plan, trigger: str, batch_id: str) -> Outcome:
    outcome = Outcome()
    if not plan.steps:
        return outcome
    with disk_lock:
        current = plan.info.real
        try:
            if signature(current) != plan.info.sig:
                raise FileOpError("The file changed after it was checked")
        except FileNotFoundError:
            return outcome
        except FileOpError as e:
            return Outcome(failed=1, messages=[str(e)])
        with SessionLocal() as db:
            applied = marks_for(db, current, plan.info.sig)
        run_id = new_id()
        for step in plan.steps:
            # A clash at an earlier step can have changed the name we planned with.
            if step.dst and current != step.src and step.action in ("move", "copy"):
                step.dst = step.dst.parent / current.name
            row = _journalled(_row(step, current, run_id, batch_id, trigger), _act)
            if row.status == "failed":
                outcome.failed += 1
                outcome.messages = [*(outcome.messages or []), row.detail or "Failed"]
                break
            outcome.done += 1
            applied.add(step.rule_key)
            if row.dst:
                landed = Path(row.dst)
                _set_mark(landed, applied, old=current if step.action != "copy" else None)
                if step.action == "copy":
                    _set_mark(current, applied)
                else:
                    current = landed
        if outcome.done:
            _count_matches({r.id for r in plan.matched})
    return outcome


def _count_matches(rule_ids: set[int]) -> None:
    with SessionLocal.begin() as db:
        for rule in db.scalars(select(Rule).where(Rule.id.in_(rule_ids))):
            rule.match_count += 1
            rule.last_matched_at = utcnow()


def bin_files(paths: Iterable[tuple[Path, Signature | None]], trigger: str, batch: str) -> Outcome:
    """Send files the user picked to the bin, refusing any that changed since the scan."""
    outcome = Outcome(messages=[])
    assert outcome.messages is not None
    for path, expected in paths:
        with disk_lock:
            try:
                if expected and signature(path) != expected:
                    raise FileOpError("it changed after the scan")
            except (OSError, FileOpError) as e:
                outcome.failed += 1
                outcome.messages.append(f"{path.name}: {explain(e)}")
                continue
            step = Step("bin", path, None, None, None, "")
            row = _journalled(_row(step, path, new_id(), batch, trigger), _act)
        if row.status == "done":
            outcome.done += 1
        else:
            outcome.failed += 1
            outcome.messages.append(f"{path.name}: {row.detail}")
    return outcome


# --- undoing ---------------------------------------------------------------


def _unchanged(row: Activity) -> bool:
    try:
        return signature(row.dst or "") == Signature(row.dst_size or 0, row.dst_mtime_ns or 0)
    except OSError:
        return False


def _undo_row(row: Activity, moved: dict[str, str]) -> str | None:
    """Reverse one step. Returns a note for the user, or raises."""
    if row.action in ("move", "rename"):
        now = Path(moved.get(row.dst or "", row.dst or ""))
        if not now.exists():
            with SessionLocal() as db:
                later = db.scalar(
                    select(Activity).where(
                        Activity.src == str(now), Activity.status == "done", Activity.id > row.id
                    )
                )
            raise FileOpError(
                "This file was changed again later. Undo the newer change first"
                if later
                else f"{now.name} is no longer where ValidFlow put it"
            )
        back = fileops.move(now, Path(row.src))
    elif row.action in ("bin", "zip"):
        stored = Path(row.bin_path or "")
        if not stored.exists():
            raise FileOpError("This file has left the ValidFlow bin. Check your system recycle bin")
        back = fileops.move(stored, Path(row.src))
        try:
            stored.parent.rmdir()
        except OSError:
            pass
    else:
        back = Path(row.src)

    note = None
    if row.action in ("copy", "zip") and row.dst and Path(row.dst).exists():
        what = "copy" if row.action == "copy" else "zip"
        if _unchanged(row):
            bin_files([(Path(row.dst), None)], "undo", new_id())
        else:
            note = f"The {what} was edited since, so it was kept"
    if row.action != "copy":
        moved[row.src] = str(back)
        _set_mark(back, {ALL_RULES}, old=Path(row.dst) if row.dst else None)
        if back.name != Path(row.src).name:
            note = f"Restored as {back.name}, because the old name is in use"
    elif back.exists():
        _set_mark(back, {ALL_RULES})
    return note


def undo(run_id: str | None = None, batch_id: str | None = None) -> Outcome:
    outcome = Outcome(messages=[])
    assert outcome.messages is not None
    with disk_lock:
        with SessionLocal() as db:
            query = select(Activity).where(Activity.status == "done", Activity.trigger != "undo")
            query = (
                query.where(Activity.run_id == run_id)
                if run_id
                else query.where(Activity.batch_id == batch_id)
            )
            rows = list(db.scalars(query.order_by(Activity.id.desc())))
        moved: dict[str, str] = {}
        broken: set[str] = set()
        runs: set[str] = set()
        for row in rows:
            if row.run_id in broken:
                continue
            try:
                note = _undo_row(row, moved)
            except (OSError, FileOpError) as e:
                broken.add(row.run_id)
                outcome.messages.append(f"{Path(row.src).name}: {explain(e)}")
                continue
            row.status, row.undone_at = "undone", utcnow()
            if note:
                row.detail = note
                outcome.messages.append(f"{Path(row.src).name}: {note}")
            with SessionLocal.begin() as db:
                db.merge(row)
            runs.add(row.run_id)
        outcome.done, outcome.failed = len(runs - broken), len(broken)
    return outcome


# --- housekeeping ----------------------------------------------------------


def recover() -> None:
    """Settle steps that were under way when the app last stopped."""
    with SessionLocal.begin() as db:
        for row in db.scalars(select(Activity).where(Activity.status == "pending")):
            landed = row.bin_path if row.action in ("bin", "zip") else row.dst
            src_gone = not os.path.lexists(row.src)
            # The size check avoids claiming someone else's file that has the same name.
            arrived = (
                landed is not None
                and os.path.lexists(landed)
                and os.lstat(landed).st_size == row.size
            )
            if arrived and (src_gone or row.action == "copy"):
                row.status = "done"
                if row.dst and os.path.lexists(row.dst):
                    sig = signature(row.dst)
                    row.dst_size, row.dst_mtime_ns = sig.size, sig.mtime_ns
            else:
                row.status = "failed"
                row.detail = (
                    "ValidFlow stopped during this step, and the file could not be found"
                    if src_gone
                    else "ValidFlow stopped before this finished. The original was not changed"
                )


def bin_summary() -> dict[str, int]:
    count = size = 0
    if settings.bin_dir.exists():
        for folder, _, names in os.walk(settings.bin_dir):
            for name in names:
                try:
                    size += os.lstat(os.path.join(folder, name)).st_size
                    count += 1
                except OSError:
                    continue
    return {"files": count, "bytes": size}


def empty_bin(older_than_days: int = 0) -> Outcome:
    """Hand binned files to the system recycle bin. ValidFlow never erases a file."""
    from send2trash import send2trash

    outcome = Outcome(messages=[])
    assert outcome.messages is not None
    limit = utcnow() - timedelta(days=older_than_days)
    with disk_lock:
        with SessionLocal() as db:
            rows = list(
                db.scalars(
                    select(Activity).where(
                        Activity.status == "done",
                        Activity.bin_path.is_not(None),
                        Activity.created_at <= limit,
                    )
                )
            )
        for row in rows:
            path = Path(row.bin_path or "")
            try:
                if path.exists():
                    send2trash(str(path))
                    path.parent.rmdir()
            except Exception as e:  # send2trash raises different types per system
                if path.exists():
                    outcome.failed += 1
                    outcome.messages.append(f"{path.name}: {explain(e)}")
                    continue
            row.status = "expired"
            with SessionLocal.begin() as db:
                db.merge(row)
            outcome.done += 1
    return outcome
