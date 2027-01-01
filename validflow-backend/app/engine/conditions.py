"""Decide whether a file matches, and say why in plain words."""

from typing import Any

import regex

from app.engine.info import FileInfo

REGEX_TIMEOUT_S = 1.0

TEXT_OPS = {
    "contains": "contains",
    "not_contains": "doesn't contain",
    "is": "is",
    "starts_with": "starts with",
    "ends_with": "ends with",
    "matches": "matches the pattern",
}
LIST_OPS = {"in": "is", "not_in": "isn't"}
NUMBER_OPS = {"at_least": "at least", "at_most": "at most"}
FIELDS: dict[str, dict[str, str]] = {
    "name": TEXT_OPS,
    "extension": LIST_OPS,
    "kind": LIST_OPS,
    "size": NUMBER_OPS,
    "age": NUMBER_OPS,
    "folder": {k: TEXT_OPS[k] for k in ("contains", "not_contains")},
    "site": {k: TEXT_OPS[k] for k in ("contains", "not_contains")},
    "content": {k: TEXT_OPS[k] for k in ("contains", "not_contains", "matches")},
}


def _text(op: str, wanted: str, actual: str, exact_case: bool) -> bool:
    if op == "matches":
        flags = 0 if exact_case else regex.IGNORECASE
        try:
            return regex.search(wanted, actual, flags, timeout=REGEX_TIMEOUT_S) is not None
        except (regex.error, TimeoutError):
            return False  # a broken or runaway pattern matches nothing
    if not exact_case:
        wanted, actual = wanted.casefold(), actual.casefold()
    match op:
        case "contains":
            return wanted in actual
        case "not_contains":
            return wanted not in actual
        case "is":
            return wanted == actual
        case "starts_with":
            return actual.startswith(wanted)
        case "ends_with":
            return actual.endswith(wanted)
    return False


def _number(op: str, wanted: float, actual: float) -> bool:
    return actual >= wanted if op == "at_least" else actual <= wanted


def format_size(kb: float) -> str:
    for unit in ("KB", "MB", "GB"):
        if kb < 1024 or unit == "GB":
            return f"{kb:.0f} {unit}" if kb >= 10 or kb == int(kb) else f"{kb:.1f} {unit}"
        kb /= 1024
    raise AssertionError("unreachable")


def _leaf(item: dict[str, Any], info: FileInfo) -> tuple[bool, str]:
    field, op, value = item["field"], item["op"], item["value"]
    exact = bool(item.get("case_sensitive"))
    match field:
        case "name":
            # "Is" compares without the extension too, since many people never see it.
            hit = _text(op, value, info.name, exact)
            if op in ("is", "ends_with") and not hit:
                hit = _text(op, value, info.stem, exact)
            return hit, f"name {TEXT_OPS[op]} “{value}”"
        case "extension":
            wanted = [v.lower().lstrip(".") for v in value]
            found = any(info.name.lower().endswith(f".{v}") for v in wanted)
            return found == (op == "in"), f"type {LIST_OPS[op]} {', '.join(wanted)}"
        case "kind":
            return (info.kind in value) == (op == "in"), f"kind {LIST_OPS[op]} {' or '.join(value)}"
        case "size":
            label = f"size {format_size(info.size_kb)} ({NUMBER_OPS[op]} {format_size(value)})"
            return _number(op, value, info.size_kb), label
        case "age":
            label = f"last changed {info.age_days:.0f} days ago ({NUMBER_OPS[op]} {value:g})"
            return _number(op, value, info.age_days), label
        case "folder":
            return _text(op, value, str(info.path.parent), exact), (
                f"folder {TEXT_OPS[op]} “{value}”"
            )
        case "site":
            joined = "\n".join(info.origins)
            return _text(op, value, joined, exact), f"website {TEXT_OPS[op]} “{value}”"
        case "content":
            return _text(op, value, info.text, exact), f"contents {TEXT_OPS[op]} “{value}”"
    return False, f"unknown condition {field}"


def evaluate(group: dict[str, Any], info: FileInfo) -> tuple[bool, list[str]]:
    """Return (matched, reasons). An empty group matches every file."""
    items = group.get("items") or []
    if not items:
        return True, ["applies to every file"]
    any_mode = group.get("match") == "any"
    reasons: list[str] = []
    # Reading contents is slow, so cheap checks go first.
    for item in sorted(items, key=lambda i: i.get("field") == "content" or "items" in i):
        if "items" in item:
            hit, why = evaluate(item, info)
        else:
            hit, label = _leaf(item, info)
            why = [label]
        if hit:
            reasons += why
            if any_mode:
                return True, reasons
        elif not any_mode:
            return False, []
    return (not any_mode), reasons if not any_mode else []
