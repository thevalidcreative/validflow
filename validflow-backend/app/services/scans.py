"""Find duplicates and large or old files. Scanning never changes anything."""

from collections import defaultdict
from pathlib import Path
from typing import Any

from app.engine.fileops import FileOpError, Signature, digest, same_content, signature
from app.engine.info import FileInfo
from app.services import organiser, scope
from app.services.jobs import Job
from app.services.store import explain

HEAD = 1 << 16
MAX_RESULTS = 1000


def _entry(path: Path, sig: Signature) -> dict[str, Any]:
    return {
        "path": str(path), "name": path.name, "folder": str(path.parent),
        "size": sig.size, "mtime_ns": str(sig.mtime_ns), "modified": sig.mtime_ns // 10**6,
    }  # fmt: skip


def find_duplicates(job: Job, folder: Path, min_kb: int) -> dict[str, Any]:
    by_size: dict[int, list[Path]] = defaultdict(list)
    seen: set[tuple[int, int]] = set()
    skipped = 0
    for path in scope.walk(folder, recursive=True):
        if job.cancelled.is_set():
            return {"groups": [], "wasted": 0, "skipped": skipped}
        try:
            st = path.stat()
        except OSError:
            continue
        job.done += 1
        # Hard links share one copy on disk, so removing one frees nothing.
        if st.st_size >= max(1, min_kb * 1024) and (st.st_dev, st.st_ino) not in seen:
            seen.add((st.st_dev, st.st_ino))
            by_size[st.st_size].append(path)

    candidates = {size: paths for size, paths in by_size.items() if len(paths) > 1}
    job.done, job.total = 0, sum(map(len, candidates.values()))
    groups: list[dict[str, Any]] = []
    for size, paths in candidates.items():
        # Compare the first part, and read whole files only when that is equal.
        heads: dict[str, list[Path]] = defaultdict(list)
        for path in paths:
            if job.cancelled.is_set():
                return {"groups": [], "wasted": 0, "skipped": skipped}
            job.done += 1
            try:
                heads[digest(path, HEAD)].append(path)
            except OSError:
                skipped += 1
        for same_head in heads.values():
            full: dict[str, list[Path]] = defaultdict(list)
            for path in same_head if len(same_head) > 1 else []:
                if job.cancelled.is_set():
                    return {"groups": [], "wasted": 0, "skipped": skipped}
                try:
                    full[digest(path)].append(path)
                except OSError:
                    skipped += 1
            for match in full.values():
                if len(match) > 1:
                    files = []
                    for p in match:
                        try:
                            files.append(_entry(p, signature(p)))
                        except OSError:
                            continue
                    if len(files) < 2:
                        continue
                    # Suggest keeping the oldest, then the shortest path: usually the original.
                    files.sort(key=lambda f: (int(f["mtime_ns"]), len(f["path"])))
                    groups.append({"size": size, "files": files})
    groups.sort(key=lambda g: -g["size"] * (len(g["files"]) - 1))
    return {
        "groups": groups[:MAX_RESULTS],
        "wasted": sum(g["size"] * (len(g["files"]) - 1) for g in groups),
        "skipped": skipped,
    }


def bin_duplicates(groups: list[tuple[Path, list[Path]]]) -> organiser.Outcome:
    """Bin extra copies, comparing each byte for byte with the kept file first."""
    total = organiser.Outcome(messages=[])
    assert total.messages is not None
    batch = organiser.new_id()
    for keep, extras in groups:
        for extra in extras:
            with organiser.disk_lock:
                try:
                    if not same_content(keep, extra):
                        raise FileOpError("it is no longer identical to the copy you keep")
                    sig = signature(extra)
                except (OSError, FileOpError) as e:
                    total.failed += 1
                    total.messages.append(f"{extra.name}: {explain(e)}")
                    continue
                result = organiser.bin_files([(extra, sig)], "duplicates", batch)
            total.done += result.done
            total.failed += result.failed
            total.messages += result.messages or []
    return total


def find_large_or_old(job: Job, folder: Path, min_mb: float, older_days: int) -> dict[str, Any]:
    found: list[dict[str, Any]] = []
    for path in scope.walk(folder, recursive=True):
        if job.cancelled.is_set():
            break
        job.done += 1
        try:
            info = FileInfo.read(path)
        except OSError:
            continue
        if info.sig.size >= min_mb * 1024 * 1024 and info.age_days >= older_days:
            found.append(_entry(path, info.sig) | {"kind": info.kind})
    found.sort(key=lambda f: -f["size"])
    return {
        "files": found[:MAX_RESULTS],
        "total": len(found),
        "bytes": sum(f["size"] for f in found),
    }
