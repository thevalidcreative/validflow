"""Bring any earlier database up to date without changing what v1 stored."""

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, select, text

from app.core.config import settings
from app.core.db import Base, SessionLocal, engine
from app.models import Rule, Setting, WatchedFolder

log = logging.getLogger(__name__)

SCHEMA_VERSION = 2


def convert_legacy_rule(
    conditions: dict[str, Any], actions: dict[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Translate one v1 rule. Every v1 condition had to match, hence "all"."""
    items: list[dict[str, Any]] = []
    extensions = [e.strip().lower().lstrip(".") for e in conditions.get("extensions") or []]
    extensions = [e for e in extensions if e]
    if extensions:
        items.append({"field": "extension", "op": "in", "value": extensions})
    for key, field, op in (
        ("name_regex", "name", "matches"),
        ("contains_text", "content", "contains"),
        ("source_contains", "folder", "contains"),
    ):
        if conditions.get(key):
            items.append(
                {"field": field, "op": op, "value": str(conditions[key]), "case_sensitive": True}
            )
    for key, op in (("size_min_kb", "at_least"), ("size_max_kb", "at_most")):
        if conditions.get(key) is not None:
            items.append({"field": "size", "op": op, "value": float(conditions[key])})

    steps: list[dict[str, Any]] = []
    if actions.get("delete"):
        # v1 deleted for good. The bin does the same job and can be undone.
        steps.append({"type": "bin"})
    else:
        template = (actions.get("rename_template") or "").strip()
        if template and template != "{name}{ext}":
            steps.append({"type": "rename", "template": template})
        if actions.get("move_to"):
            steps.append({"type": "move", "to": actions["move_to"]})
        if not steps:
            steps.append({"type": "ignore"})
    return {"match": "all", "items": items}, steps


def _backup() -> Path:
    target = settings.db_path.with_name("validflow.before-v2.db")
    if not target.exists():
        with sqlite3.connect(settings.db_path) as source, sqlite3.connect(target) as copy:
            source.backup(copy)
        source.close()
        copy.close()
    return target


def migrate() -> None:
    with engine.connect() as connection:
        version = connection.execute(text("PRAGMA user_version")).scalar_one()
    if version >= SCHEMA_VERSION:
        Base.metadata.create_all(engine)
        return

    legacy = inspect(engine).has_table("rules")
    if legacy:
        log.info("Upgrading the v1 database; backup at %s", _backup())
    Base.metadata.create_all(engine)

    # One transaction: either the whole import happens or none of it does.
    with SessionLocal.begin() as db:
        if not db.scalar(select(WatchedFolder).limit(1)):
            # v1 always watched subfolders too. New installs stay at the top level.
            db.add(WatchedFolder(path=str(settings.default_watch_dir), recursive=legacy))
        if legacy and not db.scalar(select(Rule).limit(1)):
            rows = db.execute(
                text(
                    "SELECT id, name, priority, enabled, stop_on_match, conditions, actions"
                    " FROM rules ORDER BY priority, id"
                )
            ).mappings()
            for row in rows:
                conditions, actions = convert_legacy_rule(
                    json.loads(row["conditions"] or "{}"), json.loads(row["actions"] or "{}")
                )
                db.add(
                    Rule(
                        name=row["name"] or "Untitled rule",
                        priority=row["priority"] if row["priority"] is not None else 100,
                        enabled=bool(row["enabled"]),
                        stop_on_match=bool(row["stop_on_match"]),
                        conditions=conditions,
                        actions=actions,
                        legacy_id=row["id"],
                    )
                )
            db.merge(Setting(key="upgraded_from_v1", value=True))
        db.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))
