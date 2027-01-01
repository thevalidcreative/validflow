from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal, get_db
from app.engine.info import FileInfo
from app.engine.planner import Plan, make_plan
from app.models import Rule, WatchedFolder, iso
from app.schemas import RuleIn
from app.services import jobs, scope, suggestions
from app.services.starters import STARTERS
from app.services.watcher import folder_path

router = APIRouter(tags=["rules"])
EXPORT_FORMAT = "validflow-rules"
PREVIEW_LIMIT = 500


def rule_view(r: Rule) -> dict[str, Any]:
    return {
        "id": r.id, "name": r.name, "priority": r.priority, "enabled": r.enabled,
        "stop_on_match": r.stop_on_match, "folder_ids": r.folder_ids,
        "conditions": r.conditions, "actions": r.actions,
        "match_count": r.match_count, "last_matched_at": iso(r.last_matched_at),
    }  # fmt: skip


def plan_view(plan: Plan, folder_id: int | None = None) -> dict[str, Any]:
    return {
        "path": str(plan.info.real),
        "name": plan.info.real.name,
        "size": plan.info.sig.size,
        "folder_id": folder_id,
        "token": plan.token,
        "why": plan.reasons,
        "steps": [
            {"action": s.action, "rule": s.rule_name, "to": str(s.dst) if s.dst else None}
            for s in plan.steps
        ],
    }


def _ordered(db: Session) -> list[Rule]:
    return list(db.scalars(select(Rule).order_by(Rule.priority, Rule.id)))


def _find(db: Session, rule_id: int) -> Rule:
    rule = db.get(Rule, rule_id)
    if not rule:
        raise HTTPException(404, "That rule no longer exists")
    return rule


def _new(db: Session, data: RuleIn) -> Rule:
    last = db.scalar(select(func.max(Rule.priority))) or 0
    rule = Rule(**data.model_dump(), priority=last + 10)
    db.add(rule)
    db.flush()
    return rule


@router.get("/rules")
def list_rules(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [rule_view(r) for r in _ordered(db)]


@router.post("/rules", status_code=201)
def add_rule(data: RuleIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    rule = _new(db, data)
    db.commit()
    return rule_view(rule)


@router.put("/rules/{rule_id}")
def edit_rule(rule_id: int, data: RuleIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    rule = _find(db, rule_id)
    values = data.model_dump()
    # Only a change in what the rule does makes it run again on files it has handled.
    if values["conditions"] != rule.conditions or values["actions"] != rule.actions:
        rule.revision += 1
    for key, value in values.items():
        setattr(rule, key, value)
    db.commit()
    return rule_view(rule)


class Switch(BaseModel):
    enabled: bool


@router.patch("/rules/{rule_id}")
def switch_rule(rule_id: int, data: Switch, db: Session = Depends(get_db)) -> dict[str, Any]:
    rule = _find(db, rule_id)
    rule.enabled = data.enabled
    db.commit()
    return rule_view(rule)


@router.delete("/rules/{rule_id}", status_code=204)
def remove_rule(rule_id: int, db: Session = Depends(get_db)) -> None:
    db.delete(_find(db, rule_id))
    db.commit()


class Order(BaseModel):
    ids: list[int]


@router.post("/rules/order")
def order_rules(data: Order, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rules = {r.id: r for r in _ordered(db)}
    if set(data.ids) != set(rules) or len(data.ids) != len(rules):
        raise HTTPException(409, "The list of rules changed. Try again")
    for index, rule_id in enumerate(data.ids):
        rules[rule_id].priority = (index + 1) * 10
    db.commit()
    return [rule_view(r) for r in _ordered(db)]


class PreviewIn(BaseModel):
    rule: RuleIn


@router.post("/rules/preview")
def preview_rule(data: PreviewIn) -> dict[str, Any]:
    """Try one unsaved rule on the files that are in its folders now."""
    draft = Rule(id=0, revision=0, **data.rule.model_dump())

    def work(job: jobs.Job) -> dict[str, Any]:
        with SessionLocal() as db:
            folders = list(db.scalars(select(WatchedFolder).where(WatchedFolder.enabled)))
        if draft.folder_ids is not None:
            folders = [f for f in folders if f.id in draft.folder_ids]
        taken: set[str] = set()
        seen: set[Path] = set()
        matched = 0
        shown: list[dict[str, Any]] = []
        for folder in folders:
            for path in scope.walk(folder_path(folder), folder.recursive):
                if job.cancelled.is_set():
                    break
                if path in seen or scope.is_unfinished(path):
                    continue
                seen.add(path)
                job.done += 1
                try:
                    plan = make_plan(FileInfo.read(path), [draft], taken=taken)
                except OSError:
                    continue
                if plan.matched:
                    matched += 1
                    if len(shown) < PREVIEW_LIMIT:
                        shown.append(plan_view(plan, folder.id) | {"ignored": plan.ignored})
        return {"checked": job.done, "matched": matched, "files": shown}

    return jobs.start(work).view()


@router.get("/rules/starters")
def starters() -> list[dict[str, Any]]:
    return STARTERS


@router.get("/rules/export")
def export_rules(db: Session = Depends(get_db)) -> dict[str, Any]:
    home = str(Path.home())

    def portable(action: dict[str, Any]) -> dict[str, Any]:
        to = action.get("to")
        if to and (to == home or to.startswith((home + "/", home + "\\"))):
            return action | {"to": "~" + to[len(home) :]}
        return action

    return {
        "format": EXPORT_FORMAT,
        "version": 1,
        "exported_at": iso(datetime.now(UTC).replace(tzinfo=None)),
        "rules": [
            {
                "name": r.name, "enabled": r.enabled, "stop_on_match": r.stop_on_match,
                "conditions": r.conditions, "actions": [portable(a) for a in r.actions],
            }
            for r in _ordered(db)
        ],
    }  # fmt: skip


class ImportIn(BaseModel):
    format: str
    version: int
    rules: list[dict[str, Any]] = Field(max_length=500)


@router.post("/rules/import", status_code=201)
def import_rules(data: ImportIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Add rules from a file, switched off so they can be read before they run."""
    if data.format != EXPORT_FORMAT or data.version != 1:
        raise HTTPException(422, "This isn't a rules file ValidFlow can read")
    parsed = []
    for index, raw in enumerate(data.rules, 1):
        try:
            # Folder ids belong to the computer that exported them.
            parsed.append(RuleIn.model_validate(raw | {"enabled": False, "folder_ids": None}))
        except ValidationError as e:
            name = str(raw.get("name") or f"number {index}")[:120]
            raise HTTPException(422, f"Rule “{name}”: {first_message(e.errors())}") from e
    rules = [_new(db, r) for r in parsed]
    db.commit()
    return {"added": len(rules)}


@router.get("/suggestions")
def list_suggestions() -> list[dict[str, Any]]:
    return suggestions.suggest()


class Dismiss(BaseModel):
    key: str


@router.post("/suggestions/dismiss", status_code=204)
def dismiss_suggestion(data: Dismiss) -> None:
    suggestions.dismiss(data.key)


def first_message(errors: Any) -> str:
    """The most useful validation message, in plain words."""
    errors = list(errors)
    ours = next((e for e in errors if e["type"] == "value_error"), None)
    if ours:
        return str(ours["msg"]).removeprefix("Value error, ")
    error = errors[0]
    place = str(error["loc"][-1]).replace("_", " ") if error.get("loc") else "value"
    return f"Check {place}: {str(error['msg']).lower()}"
