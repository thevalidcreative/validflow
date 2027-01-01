"""Work out what the rules would do to a file without touching it.

Previews and real runs both use this, so they can't disagree.
"""

import hashlib
import json
import os
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from app.engine import naming
from app.engine.conditions import evaluate
from app.engine.fileops import free_name
from app.engine.info import FileInfo
from app.models import Rule

ALL_RULES = "*"


@dataclass
class Step:
    action: str
    src: Path
    dst: Path | None
    rule_id: int | None
    rule_name: str | None
    rule_key: str
    note: str | None = None


@dataclass
class Plan:
    info: FileInfo
    steps: list[Step] = field(default_factory=list)
    reasons: list[dict[str, Any]] = field(default_factory=list)
    matched: list[Rule] = field(default_factory=list)
    ignored: bool = False

    @property
    def token(self) -> str:
        """Identifies this exact plan, so a run can refuse what the preview didn't show.

        Names are left out: unticking one file can renumber another.
        """
        data = [str(self.info.real), self.info.sig.size, self.info.sig.mtime_ns]
        steps = [[s.action, s.rule_key, str(s.dst.parent) if s.dst else None] for s in self.steps]
        return hashlib.sha256(json.dumps([data, steps]).encode()).hexdigest()[:24]


def rule_key(rule: Rule) -> str:
    return f"{rule.id}:{rule.revision}"


def _same_folder(a: Path, b: Path) -> bool:
    return os.path.normcase(a) == os.path.normcase(b)


def make_plan(
    info: FileInfo,
    rules: Iterable[Rule],
    done: set[str] | None = None,
    taken: set[str] | None = None,
) -> Plan:
    """`done` are rules already applied to this file; `taken` are names planned so far."""
    plan = Plan(info)
    done = done or set()
    taken = taken if taken is not None else set()
    virtual = replace(info)
    if ALL_RULES in done:
        return plan

    for rule in rules:
        key = rule_key(rule)
        if key in done:
            continue
        hit, why = evaluate(rule.conditions, virtual)
        if not hit:
            continue
        plan.matched.append(rule)
        plan.reasons.append({"rule": rule.name, "why": why})

        def add(
            action: str, src: Path, dst: Path | None, rule: Rule = rule, key: str = key
        ) -> None:
            plan.steps.append(Step(action, src, dst, rule.id, rule.name, key))
            if dst:
                taken.add(str(dst).casefold())

        for action in rule.actions:
            kind, current = action["type"], virtual.path
            if kind == "ignore":
                plan.ignored = True
                return plan
            if kind == "bin":
                add("bin", current, None)
                return plan
            if kind == "zip":
                folder = (
                    naming.render_folder(action["to"], virtual)
                    if action.get("to")
                    else current.parent
                )
                add("zip", current, free_name(folder / f"{virtual.stem}.zip", taken))
                return plan
            if kind == "rename":
                wanted = current.with_name(naming.render_name(action["template"], virtual))
                if wanted.name == current.name:
                    continue
            else:
                wanted = naming.render_folder(action["to"], virtual) / current.name
                if _same_folder(wanted.parent, current.parent):
                    continue  # already where the rule wants it
                if action.get("on_conflict") == "skip" and os.path.lexists(wanted):
                    return plan
            target = free_name(wanted, taken)
            add(kind, current, target)
            if kind != "copy":
                virtual.path = target
        if rule.stop_on_match:
            return plan
    return plan
