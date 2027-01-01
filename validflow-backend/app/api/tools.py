"""Organise existing files, clean-up scans, the bin, settings and background jobs."""

import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import outcome_view, scan_folder
from app.api.rules import plan_view
from app.core.config import settings
from app.core.db import SessionLocal, get_db
from app.engine.fileops import Signature
from app.models import Activity, WatchedFolder
from app.runtime import watcher
from app.schemas import Preferences
from app.services import jobs, organiser, scans, scope, store
from app.services.watcher import folder_path

router = APIRouter(tags=["tools"])


@router.get("/state")
def state(db: Session = Depends(get_db)) -> dict[str, Any]:
    latest = db.scalar(select(func.max(Activity.id)).where(Activity.status != "pending"))
    return watcher.state() | {
        "latest_activity": latest or 0,
        "upgraded_from_v1": store.get_setting("upgraded_from_v1", False),
        "old_engine_running": store.get_setting("old_engine_running", False),
    }


@router.post("/upgrade-seen", status_code=204)
def upgrade_seen() -> None:
    store.set_setting("upgraded_from_v1", False)


class PauseIn(BaseModel):
    minutes: int | None = Field(None, ge=1, le=10080)


@router.post("/pause", status_code=204)
def pause(data: PauseIn) -> None:
    watcher.pause(data.minutes)


@router.post("/resume", status_code=204)
def resume() -> None:
    watcher.resume()


@router.get("/settings")
def get_settings() -> dict[str, Any]:
    return store.get_preferences().model_dump() | {"data_dir": str(settings.data_dir)}


@router.put("/settings")
def put_settings(data: Preferences) -> dict[str, Any]:
    store.set_setting("preferences", data.model_dump())
    watcher.reload()
    return get_settings()


# --- organise existing files


class OrganiseIn(BaseModel):
    folder_ids: list[int] | None = None


@router.post("/organise/preview")
def organise_preview(data: OrganiseIn) -> dict[str, Any]:
    def work(job: jobs.Job) -> dict[str, Any]:
        with SessionLocal() as db:
            folders = list(db.scalars(select(WatchedFolder).where(WatchedFolder.enabled)))
        taken: set[str] = set()
        seen: set[Path] = set()
        found = []
        # Most specific folder first, matching how new files are assigned.
        for folder in sorted(folders, key=lambda f: -len(f.path)):
            for path in scope.walk(folder_path(folder), folder.recursive):
                if job.cancelled.is_set():
                    break
                if path in seen or scope.is_unfinished(path):
                    continue
                seen.add(path)
                if data.folder_ids is not None and folder.id not in data.folder_ids:
                    continue
                job.done += 1
                try:
                    plan = organiser.plan_file(path, folder.id, manual=True, taken=taken)
                except OSError:
                    continue
                if plan.steps:
                    found.append(plan_view(plan, folder.id))
        return {"checked": job.done, "files": found}

    return jobs.start(work).view()


class RunItem(BaseModel):
    path: str
    folder_id: int
    token: str


class RunIn(BaseModel):
    items: list[RunItem] = Field(min_length=1, max_length=100_000)


@router.post("/organise/run")
def organise_run(data: RunIn) -> dict[str, Any]:
    """Apply what a preview showed. Anything that would now go differently is skipped."""

    def work(job: jobs.Job) -> dict[str, Any]:
        job.total = len(data.items)
        batch = organiser.new_id()
        total = organiser.Outcome(messages=[])
        assert total.messages is not None
        for item in data.items:
            if job.cancelled.is_set():
                break
            path = Path(item.path)
            with organiser.disk_lock:
                try:
                    plan = organiser.plan_file(path, item.folder_id, manual=True)
                    same = plan.token == item.token
                except OSError:
                    same = False
                if same:
                    result = organiser.execute(plan, "manual", batch)
                    total.done += 1 if result.done and not result.failed else 0
                    total.failed += 1 if result.failed else 0
                    total.messages += [f"{path.name}: {m}" for m in result.messages or []]
                else:
                    total.failed += 1
                    total.messages.append(f"{path.name}: changed since the preview, so skipped")
            job.done += 1
        return outcome_view(total) | {"batch_id": batch}

    return jobs.start(work).view()


# --- clean-up


class DuplicatesIn(BaseModel):
    folder: str
    min_kb: int = Field(1, ge=0)


@router.post("/scan/duplicates")
def scan_duplicates(data: DuplicatesIn) -> dict[str, Any]:
    folder = scan_folder(data.folder)
    return jobs.start(lambda job: scans.find_duplicates(job, folder, data.min_kb)).view()


class LargeIn(BaseModel):
    folder: str
    min_mb: float = Field(100, ge=0)
    older_days: int = Field(0, ge=0)


@router.post("/scan/large")
def scan_large(data: LargeIn) -> dict[str, Any]:
    folder = scan_folder(data.folder)
    return jobs.start(
        lambda job: scans.find_large_or_old(job, folder, data.min_mb, data.older_days)
    ).view()


class DuplicateGroup(BaseModel):
    keep: str
    remove: list[str] = Field(min_length=1)


class BinDuplicatesIn(BaseModel):
    groups: list[DuplicateGroup] = Field(min_length=1)


def _removable(raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute() or ".." in path.parts or scope.is_ignored_file(path):
        raise HTTPException(422, f"ValidFlow can't bin {path.name}")
    if problem := scope.problem_with(path.parent):
        raise HTTPException(422, problem)
    return path


@router.post("/bin/duplicates")
def bin_duplicates(data: BinDuplicatesIn) -> dict[str, Any]:
    groups = [(Path(g.keep), [_removable(p) for p in g.remove]) for g in data.groups]
    removed = {os.path.normcase(p) for _, extras in groups for p in extras}
    if any(os.path.normcase(keep) in removed for keep, _ in groups):
        raise HTTPException(422, "At least one copy has to stay")
    return jobs.start(lambda _: outcome_view(scans.bin_duplicates(groups))).view()


class BinItem(BaseModel):
    path: str
    size: int
    mtime_ns: str


class BinIn(BaseModel):
    items: list[BinItem] = Field(min_length=1)


@router.post("/bin/files")
def bin_files(data: BinIn) -> dict[str, Any]:
    try:
        items = [(_removable(i.path), Signature(i.size, int(i.mtime_ns))) for i in data.items]
    except ValueError as e:
        raise HTTPException(422, "The scan result isn't valid. Scan again") from e
    return jobs.start(
        lambda _: outcome_view(organiser.bin_files(items, "cleanup", organiser.new_id()))
    ).view()


@router.get("/bin")
def bin_summary() -> dict[str, int]:
    return organiser.bin_summary()


@router.post("/bin/empty")
def empty_bin() -> dict[str, Any]:
    return jobs.start(lambda _: outcome_view(organiser.empty_bin())).view()


# --- jobs


def _job(job_id: str) -> jobs.Job:
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "That task has ended")
    return job


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    return _job(job_id).view()


@router.post("/jobs/{job_id}/cancel", status_code=204)
def job_cancel(job_id: str) -> None:
    _job(job_id).cancelled.set()
