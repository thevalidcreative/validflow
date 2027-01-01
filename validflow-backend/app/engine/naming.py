"""Patterns such as `{modified:%Y-%m} {name}` for new names and destination folders."""

import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from app.engine.info import FileInfo

TOKEN = re.compile(r"\{(\w+)(?::([^{}]*))?\}")
TOKENS = ("name", "ext", "date", "modified", "kind", "folder", "site")
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)
MAX_NAME_BYTES = 240


class PatternError(ValueError):
    pass


def clean(name: str) -> str:
    """Make text safe as one file or folder name on every system we support."""
    name = _BAD.sub("-", name).strip().rstrip(". ")
    if name in ("", ".", ".."):
        return "untitled"
    return f"_{name}" if _RESERVED.fullmatch(name) else name


def check(pattern: str) -> None:
    for match in TOKEN.finditer(pattern):
        if match[1] not in TOKENS:
            raise PatternError(f"{{{match[1]}}} is not a placeholder ValidFlow knows")
        if match[2] is not None and match[1] not in ("date", "modified"):
            raise PatternError(f"{{{match[1]}}} does not take a format")
    if re.search(r"[{}]", TOKEN.sub("", pattern)):
        raise PatternError("There is an unmatched { or } in the pattern")


def _value(token: str, fmt: str | None, info: FileInfo) -> str:
    match token:
        case "name":
            return info.stem
        case "ext":
            return info.dotted_extension
        case "date":  # v1 used this compact form, so it stays the default
            return datetime.fromtimestamp(info.now).strftime(fmt or "%Y%m%d")
        case "modified":
            return datetime.fromtimestamp(info.modified).strftime(fmt or "%Y-%m-%d")
        case "kind":
            return info.kind.capitalize()
        case "folder":
            return info.path.parent.name
        case "site":
            hosts = [urlsplit(u).hostname for u in info.origins]
            return next((h.removeprefix("www.") for h in hosts if h), "unknown site")
    raise PatternError(f"{{{token}}} is not a placeholder ValidFlow knows")


def _fill(pattern: str, info: FileInfo) -> str:
    # Values are cleaned first, so a file called "../../x" can't steer the destination.
    def value(m: re.Match[str]) -> str:
        raw = _value(m[1], m[2], info)
        return raw if m[1] == "ext" else _BAD.sub("-", raw)

    return TOKEN.sub(value, pattern)


def render_name(pattern: str, info: FileInfo) -> str:
    stem = _fill(pattern, info)
    ext = info.dotted_extension
    # Never drop the extension just because the pattern forgot {ext}.
    if ext and "{ext}" not in pattern and not stem.lower().endswith(ext.lower()):
        stem += ext
    name = clean(stem)
    if len(name.encode()) > MAX_NAME_BYTES:
        keep = MAX_NAME_BYTES - len(ext.encode())
        base = name[: -len(ext)] if ext and name.endswith(ext) else name
        name = base.encode()[:keep].decode("utf-8", "ignore").rstrip(". ") + ext
    return name


def render_folder(pattern: str, info: FileInfo) -> Path:
    expanded = os.path.expanduser(pattern)
    anchor = Path(expanded).anchor
    parts = re.split(r"[/\\]" if os.sep == "\\" else "/", expanded[len(anchor) :])
    filled = []
    for part in parts:
        if not part or part == ".":
            continue
        value = _fill(part, info)
        filled.append(clean(value) if TOKEN.search(part) else value)
    return Path(anchor, *filled)
