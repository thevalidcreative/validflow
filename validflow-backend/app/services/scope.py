"""Which files and folders ValidFlow may touch on its own."""

import os
import sys
from collections.abc import Iterator
from pathlib import Path

from app.core.config import settings
from app.engine.fileops import PART_PREFIX

# Names browsers and download tools use until a file is complete.
UNFINISHED = (
    ".crdownload", ".part", ".partial", ".download", ".opdownload", ".tmp", ".temp",
    ".aria2", ".!ut", ".!qb", ".bc!", ".filepart", ".ytdl",
)  # fmt: skip
_SYSTEM_FILES = {"desktop.ini", "thumbs.db", "icon\r"}
# Folders that are really one thing: moving a file out of them breaks it.
_BUNDLES = (".app", ".photoslibrary", ".musiclibrary", ".bundle", ".framework", ".rtfd", ".pkg")
_SKIP_DIRS = {"node_modules", "__pycache__", "$recycle.bin", "system volume information"}


def is_unfinished(path: Path) -> bool:
    if path.name.lower().endswith(UNFINISHED):
        return True
    # Firefox keeps an empty `a.pdf` beside `a.pdf.part` while it downloads.
    return any(os.path.lexists(f"{path}{s}") for s in (".part", ".crdownload", ".aria2"))


def is_ignored_file(path: Path) -> bool:
    name = path.name
    return (
        name.startswith((".", "~$", PART_PREFIX))
        or name.lower() in _SYSTEM_FILES
        or path.is_symlink()
    )


def is_ignored_dir(path: Path) -> bool:
    name = path.name.lower()
    return (
        name.startswith(".")
        or name in _SKIP_DIRS
        or name.endswith(_BUNDLES)
        or path == settings.data_dir
        or path.is_symlink()
        or (path / ".git").exists()  # a code project belongs together
    )


def allowed_in(root: Path, recursive: bool, path: Path) -> bool:
    """Whether `path` is a file that rules on `root` may handle."""
    try:
        relative = path.relative_to(root)
    except ValueError:
        return False
    if len(relative.parts) > 1:
        if not recursive:
            return False
        folder = root
        for part in relative.parts[:-1]:
            folder = folder / part
            if is_ignored_dir(folder):
                return False
    return not is_ignored_file(path)


def walk(root: Path, recursive: bool) -> Iterator[Path]:
    """Files under `root` in a stable order, skipping anything off limits."""
    try:
        entries = sorted(os.scandir(root), key=lambda e: e.name.casefold())
    except OSError:
        return
    for entry in entries:
        path = Path(entry.path)
        try:
            if entry.is_file(follow_symlinks=False):
                if not is_ignored_file(path):
                    yield path
            elif recursive and entry.is_dir(follow_symlinks=False) and not is_ignored_dir(path):
                yield from walk(path, True)
        except OSError:
            continue


def problem_with(folder: Path) -> str | None:
    """Why a folder must not be watched or scanned, or None when it is fine."""
    resolved = folder.resolve()
    if resolved == Path(resolved.anchor):
        return "That is the whole disk. Choose a folder inside it"
    data_dir = settings.data_dir.resolve()
    if resolved == data_dir or data_dir in resolved.parents:
        return "ValidFlow keeps its own data there"
    if sys.platform == "win32":
        system = [os.environ.get("SYSTEMROOT"), os.environ.get("PROGRAMFILES"),
                  os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMDATA")]  # fmt: skip
        roots = [Path(p) for p in system if p]
    else:
        names = ["bin", "boot", "dev", "etc", "lib", "lib64", "proc", "run", "sbin", "sys", "usr",
                 "System", "Library", "Applications"]  # fmt: skip
        roots = [Path("/") / n for n in names]
    # On a Mac, /etc is a link to /private/etc.
    roots += [r.resolve() for r in roots]
    if any(resolved == r or r in resolved.parents for r in roots):
        return "That is a system folder, and moving files there could break your computer"
    return None
