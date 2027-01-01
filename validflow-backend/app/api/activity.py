from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.common import outcome_view
from app.core.db import get_db
from app.engine.kinds import kind_of
from app.models import Activity, ErrorLog, iso, utcnow
from app.services import organiser

router = APIRouter(tags=["activity"])


def _step(a: Activity) -> dict[str, Any]:
    return {
        "id": a.id, "action": a.action, "src": a.src, "dst": a.dst, "status": a.status,
        "detail": a.detail, "rule": a.rule_name,
    }  # fmt: skip


@router.get("/activity")
def list_activity(
    db: Session = Depends(get_db),
    before: int | None = None,
    q: str = "",
    action: str | None = None,
    status: Literal["done", "undone", "failed", "expired"] | None = None,
    limit: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    """History, newest first, one entry per file."""
    newest = func.max(Activity.id).label("newest")
    runs = select(Activity.run_id, newest).group_by(Activity.run_id)
    matching = select(Activity.run_id)
    if q.strip():
        like = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        matching = matching.where(
            or_(
                Activity.src.ilike(like, escape="\\"),
                Activity.dst.ilike(like, escape="\\"),
                Activity.rule_name.ilike(like, escape="\\"),
            )
        )
    if action:
        matching = matching.where(Activity.action == action)
    if status:
        matching = matching.where(Activity.status == status)
    runs = runs.where(Activity.run_id.in_(matching))
    if before:
        runs = runs.having(newest < before)
    page = db.execute(runs.order_by(newest.desc()).limit(limit + 1)).all()
    ids = [r.run_id for r in page[:limit]]
    steps: dict[str, list[Activity]] = {i: [] for i in ids}
    for row in db.scalars(select(Activity).where(Activity.run_id.in_(ids)).order_by(Activity.id)):
        steps[row.run_id].append(row)
    entries = []
    for run_id in ids:
        rows = steps[run_id]
        first = rows[0]
        entries.append(
            {
                "run_id": run_id, "batch_id": first.batch_id, "at": iso(first.created_at),
                "trigger": first.trigger, "name": Path(first.src).name, "size": first.size,
                "can_undo": first.trigger != "undo" and any(r.status == "done" for r in rows),
                "steps": [_step(r) for r in rows],
            }
        )  # fmt: skip
    return {"entries": entries, "next": page[limit - 1].newest if len(page) > limit else None}


class UndoIn(BaseModel):
    run_id: str | None = None
    batch_id: str | None = None


@router.post("/activity/undo")
def undo(data: UndoIn) -> dict[str, object]:
    if bool(data.run_id) == bool(data.batch_id):
        raise HTTPException(422, "Choose one change or one batch to undo")
    outcome = organiser.undo(data.run_id, data.batch_id)
    if not outcome.done and not outcome.failed:
        raise HTTPException(409, "There is nothing left to undo here")
    return outcome_view(outcome)


@router.get("/stats")
def stats(db: Session = Depends(get_db), offset_minutes: int = Query(0, ge=-900, le=900)) -> Any:
    """Counts per local day for the last two weeks. `offset_minutes` is local minus UTC."""
    shift = timedelta(minutes=offset_minutes)
    today = (utcnow() + shift).date()
    days = [today - timedelta(days=n) for n in range(13, -1, -1)]
    start = datetime.combine(days[0], datetime.min.time()) - shift
    per_day = {d: 0 for d in days}
    kinds: dict[str, int] = {}
    seen: set[str] = set()
    rows = db.scalars(
        select(Activity).where(
            Activity.created_at >= start, Activity.status.in_(("done", "expired")),
            Activity.trigger != "undo",
        )
    )  # fmt: skip
    for row in rows:
        if row.run_id in seen:
            continue
        seen.add(row.run_id)
        day = (row.created_at + shift).date()
        if day in per_day:
            per_day[day] += 1
        kind = kind_of(Path(row.src).suffix)
        kinds[kind] = kinds.get(kind, 0) + 1
    total = db.scalar(
        select(func.count(func.distinct(Activity.run_id))).where(
            Activity.status.in_(("done", "expired")), Activity.trigger != "undo"
        )
    )
    return {
        "days": [{"day": d.isoformat(), "files": n} for d, n in per_day.items()],
        "kinds": sorted(({"kind": k, "files": n} for k, n in kinds.items()),
                        key=lambda x: -int(str(x["files"]))),
        "total": total or 0,
    }  # fmt: skip


@router.get("/errors")
def errors(db: Session = Depends(get_db), limit: int = Query(200, ge=1, le=1000)) -> Any:
    rows = db.scalars(select(ErrorLog).order_by(ErrorLog.id.desc()).limit(limit))
    return [
        {"id": e.id, "title": e.error_name, "message": e.message, "path": e.file_path,
         "at": iso(e.timestamp.replace(tzinfo=None))}
        for e in rows
    ]  # fmt: skip
