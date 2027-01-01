"""Suggest rules from what is already in the watched folders.

Plain counting of names and types, on this computer. Every suggestion says what it is
based on, and nothing changes until the user saves it as a rule.
"""

import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.db import SessionLocal
from app.engine.info import FileInfo
from app.engine.naming import clean
from app.engine.planner import make_plan
from app.models import WatchedFolder
from app.services import organiser, scope, store
from app.services.starters import VIDEOS
from app.services.watcher import folder_path

MIN_FILES = 3
MAX_FILES = 2000
MAX_SUGGESTIONS = 6
_WORD = re.compile(r"[^\W\d_]{4,}")
_COMMON = {
    "copy", "final", "draft", "download", "downloads", "file", "files", "image", "document",
    "untitled", "with", "from", "this", "that", "version", "whatsapp", "signal", "screenshot",
    "screen", "shot", "photo", "scan", "page", "http", "https", "unconfirmed", "setup",
    "installer", "windows", "linux", "macos", "darwin", "amd", "arm", "release",
}  # fmt: skip
_HOMES = {
    "image": "~/Pictures/Sorted", "video": f"{VIDEOS}/Sorted", "audio": "~/Music/Sorted",
    "document": "~/Documents/Sorted", "spreadsheet": "~/Documents/Spreadsheets",
    "presentation": "~/Documents/Presentations", "archive": "~/Documents/Archives",
    "installer": "~/Downloads/Installers", "font": "~/Documents/Fonts",
}  # fmt: skip


def reads_contents(group: dict[str, Any]) -> bool:
    return any(i.get("field") == "content" or reads_contents(i) for i in group.get("items", []))


def words(name: str) -> set[str]:
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", Path(name).stem)
    return {w.lower() for w in _WORD.findall(spaced)} - _COMMON


def _suggestion(
    key: str, title: str, why: str, files: list[FileInfo], folder_id: int,
    items: list[dict[str, Any]], to: str,
) -> dict[str, Any]:  # fmt: skip
    return {
        "key": key, "title": title, "why": why, "count": len(files),
        "examples": [f.name for f in files[:3]],
        "rule": {
            "name": title, "enabled": True, "stop_on_match": True, "folder_ids": [folder_id],
            "conditions": {"match": "all", "items": items},
            "actions": [{"type": "move", "to": to}],
        },
    }  # fmt: skip


def _for_folder(folder: WatchedFolder) -> list[dict[str, Any]]:
    root = folder_path(folder)
    with SessionLocal() as db:
        rules = organiser.rules_for(db, folder.id)
    loose: list[FileInfo] = []
    for path in scope.walk(root, recursive=False):
        if len(loose) >= MAX_FILES:
            break
        try:
            info = FileInfo.read(path)
        except OSError:
            continue
        # Reading every document here would be slow, so content rules are left out.
        cheap = [r for r in rules if not reads_contents(r.conditions)]
        plan = make_plan(info, cheap)
        if not plan.matched and not scope.is_unfinished(path):
            loose.append(info)

    found: list[dict[str, Any]] = []
    used: set[Path] = set()

    def left(files: list[FileInfo]) -> list[FileInfo]:
        return [f for f in files if f.real not in used]

    by_word: dict[str, list[FileInfo]] = defaultdict(list)
    for info in loose:
        for word in words(info.name):
            by_word[word].append(info)

    def name_has(word: str) -> list[dict[str, Any]]:
        return [{"field": "name", "op": "contains", "value": word}]

    # 1. A subfolder already holds files like these.
    try:
        subfolders = [
            p for p in sorted(root.iterdir()) if p.is_dir() and not scope.is_ignored_dir(p)
        ]
    except OSError:
        subfolders = []
    for sub in subfolders[:100]:
        inside = Counter(
            w for i, p in enumerate(scope.walk(sub, False)) if i < 300 for w in words(p.name)
        )
        known = {w for w, n in inside.items() if n >= 2} | words(sub.name)
        best = max(known, key=lambda w: (len(left(by_word.get(w, []))), w), default=None)
        files = left(by_word.get(best, [])) if best else []
        if best and len(files) >= 2:
            used.update(f.real for f in files)
            found.append(_suggestion(
                f"{folder.id}:folder:{sub.name}:{best}", f"{best.capitalize()} to {sub.name}",
                f"The folder “{sub.name}” already matches the word “{best}”, and "
                f"{len(files)} loose files do too",
                files, folder.id, name_has(best), str(sub),
            ))  # fmt: skip

    # 2. Several files share an uncommon word.
    for word, every in sorted(by_word.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        files = left(every)
        if MIN_FILES <= len(files) < max(10, len(loose) * 0.8):
            used.update(f.real for f in files)
            title = word.capitalize()
            found.append(_suggestion(
                f"{folder.id}:word:{word}", title,
                f"{len(files)} files have “{word}” in their name",
                files, folder.id, name_has(word), f"~/Documents/{clean(title)}",
            ))  # fmt: skip

    # 3. Many files of one kind.
    by_kind: dict[str, list[FileInfo]] = defaultdict(list)
    for info in left(loose):
        by_kind[info.kind].append(info)
    for kind, files in sorted(by_kind.items(), key=lambda kv: -len(kv[1])):
        if kind in _HOMES and len(files) >= MIN_FILES:
            to = _HOMES[kind]
            label = {"audio": "Audio files"}.get(kind, f"{kind.capitalize()}s")
            found.append(_suggestion(
                f"{folder.id}:kind:{kind}", label,
                f"{len(files)} {label.lower()} have no rule",
                files, folder.id, [{"field": "kind", "op": "in", "value": [kind]}], to,
            ))  # fmt: skip
    return found


def suggest() -> list[dict[str, Any]]:
    dismissed = set(store.get_setting("dismissed_suggestions", []))
    with SessionLocal() as db:
        folders = list(db.scalars(select(WatchedFolder).where(WatchedFolder.enabled.is_(True))))
    found = [s for folder in folders for s in _for_folder(folder) if s["key"] not in dismissed]
    found.sort(key=lambda s: -s["count"])
    return found[:MAX_SUGGESTIONS]


def dismiss(key: str) -> None:
    dismissed = store.get_setting("dismissed_suggestions", [])
    store.set_setting("dismissed_suggestions", sorted({*dismissed, key}))
