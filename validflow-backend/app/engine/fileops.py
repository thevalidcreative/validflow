"""File operations that never overwrite and never leave a file in neither place.

Every move is "make it appear at the destination, then remove the source", and the
destination is claimed in one atomic step, so another program creating the same name at
the same moment makes us pick a new name instead of overwriting it.
"""

import errno
import hashlib
import os
import shutil
import sys
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

PART_PREFIX = ".validflow-"
_COMPOUND = (".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst")
_NO_HARDLINKS = {
    errno.EPERM,
    errno.EACCES,
    errno.ENOTSUP,
    errno.EOPNOTSUPP,
    errno.ENOSYS,
    errno.EMLINK,
    errno.EINVAL,
}


class FileOpError(Exception):
    """A failure with a message meant for the user."""


@dataclass(frozen=True)
class Signature:
    size: int
    mtime_ns: int


def signature(path: str | Path) -> Signature:
    st = os.stat(path, follow_symlinks=False)
    return Signature(st.st_size, st.st_mtime_ns)


def split_name(name: str) -> tuple[str, str]:
    """Like splitext, but keeps `.tar.gz` together."""
    for ext in _COMPOUND:
        if name.lower().endswith(ext) and len(name) > len(ext):
            return name[: -len(ext)], name[-len(ext) :]
    return os.path.splitext(name)


def numbered(path: Path, n: int) -> Path:
    if n == 0:
        return path
    stem, ext = split_name(path.name)
    return path.with_name(f"{stem} ({n}){ext}")


def free_name(path: Path, taken: set[str] | None = None) -> Path:
    """The name a move would most likely get. Only the move itself is authoritative."""
    n = 0
    while True:
        candidate = numbered(path, n)
        if not os.path.lexists(candidate) and (not taken or _key(candidate) not in taken):
            return candidate
        n += 1


def _key(path: Path) -> str:
    return str(path).casefold()


def digest(path: str | Path, limit: int | None = None) -> str:
    h = hashlib.blake2b(digest_size=32)
    left = limit
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20 if left is None else min(1 << 20, left)):
            h.update(chunk)
            if left is not None:
                left -= len(chunk)
                if left <= 0:
                    break
    return h.hexdigest()


def _publish(src: Path, dst: Path) -> None:
    """Move within one volume, raising FileExistsError if `dst` exists."""
    if sys.platform == "win32":
        os.rename(src, dst)  # already refuses to overwrite
        return
    try:
        os.link(src, dst, follow_symlinks=False)
    except FileExistsError:
        raise
    except OSError as e:
        if e.errno not in _NO_HARDLINKS:
            raise
    else:
        try:
            os.unlink(src)
        except OSError:
            os.unlink(dst)  # the source is still there; drop the second name
            raise
        return
    # exFAT and some network drives have no hard links: claim the name, then replace
    # our own empty placeholder.
    fd = os.open(dst, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        ours = os.fstat(fd)
    finally:
        os.close(fd)
    now = os.stat(dst, follow_symlinks=False)
    if now.st_size != 0 or now.st_ino != ours.st_ino:
        raise FileExistsError(errno.EEXIST, "Name was taken", str(dst))
    try:
        os.replace(src, dst)
    except OSError:
        if os.path.lexists(dst) and os.stat(dst).st_size == 0:
            os.unlink(dst)
        raise


def _first_free(src: Path, dst: Path, place: Callable[[Path, Path], None]) -> Path:
    for n in range(10_000):
        candidate = numbered(dst, n)
        if os.path.lexists(candidate):
            continue
        try:
            place(src, candidate)
            return candidate
        except FileExistsError:
            continue
    raise FileOpError(f"Too many files are already called {dst.name}")


def _verified_copy(src: Path, folder: Path) -> Path:
    """Copy to a hidden part file beside the destination and check every byte."""
    before = signature(src)
    if shutil.disk_usage(folder).free < before.size + (1 << 20):
        raise FileOpError(f"Not enough space in {folder}")
    part = folder / f"{PART_PREFIX}{uuid.uuid4().hex}.part"
    try:
        shutil.copy2(src, part)
        if digest(src) != digest(part) or signature(src) != before:
            raise FileOpError(f"{src.name} changed while it was being copied")
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return part


def _retry_if_locked(action: Callable[[], Path]) -> Path:
    for attempt in range(5):
        try:
            return action()
        except PermissionError:
            # Virus scanners and previewers hold files open briefly on Windows.
            if sys.platform != "win32" or attempt == 4:
                raise
            time.sleep(0.4)
    raise AssertionError("unreachable")


def _require_file(src: Path) -> None:
    if src.is_symlink() or not src.is_file():
        raise FileOpError(f"{src} is not there any more")


def move(src: Path, dst: Path) -> Path:
    """Move a file and return where it landed, numbered if `dst` was taken."""
    _require_file(src)
    dst.parent.mkdir(parents=True, exist_ok=True)

    def attempt() -> Path:
        try:
            return _first_free(src, dst, _publish)
        except OSError as e:
            if e.errno != errno.EXDEV and getattr(e, "winerror", None) != 17:
                raise
        before = signature(src)
        part = _verified_copy(src, dst.parent)
        try:
            final = _first_free(part, dst, _publish)
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        try:
            if signature(src) != before:
                raise FileOpError(f"{src.name} changed while it was being moved")
            os.unlink(src)
        except BaseException:
            final.unlink(missing_ok=True)  # the original is intact
            raise
        return final

    return _retry_if_locked(attempt)


def copy(src: Path, dst: Path) -> Path:
    _require_file(src)
    dst.parent.mkdir(parents=True, exist_ok=True)

    def attempt() -> Path:
        part = _verified_copy(src, dst.parent)
        try:
            return _first_free(part, dst, _publish)
        except BaseException:
            part.unlink(missing_ok=True)
            raise

    return _retry_if_locked(attempt)


def zip_file(src: Path, dst: Path) -> Path:
    """Zip one file and verify the archive. The source is left in place."""
    import zipfile

    _require_file(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    before = signature(src)
    part = dst.parent / f"{PART_PREFIX}{uuid.uuid4().hex}.part"
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as archive:
            archive.write(src, src.name)
        with zipfile.ZipFile(part) as archive:
            info = archive.getinfo(src.name)
            if archive.testzip() is not None or info.file_size != before.size:
                raise FileOpError(f"The archive of {src.name} did not verify")
        if signature(src) != before:
            raise FileOpError(f"{src.name} changed while it was being zipped")
        return _first_free(part, dst, _publish)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def same_content(a: Path, b: Path) -> bool:
    """True when two different files on disk have identical bytes."""
    if os.path.samefile(a, b) or os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            ca, cb = fa.read(1 << 20), fb.read(1 << 20)
            if ca != cb:
                return False
            if not ca:
                return True
