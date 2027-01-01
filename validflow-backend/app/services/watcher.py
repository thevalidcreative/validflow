"""Notice new files, wait until they are complete, then hand them to the organiser.

File events only add paths to a queue. One worker thread does everything else, so a slow
download never holds up the files behind it.
"""

import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from datetime import time as clock
from pathlib import Path
from typing import Any

from sqlalchemy import select
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer
from watchdog.observers.polling import PollingObserver

from app.core.db import SessionLocal
from app.engine.fileops import Signature, signature
from app.models import WatchedFolder
from app.services import organiser, scope, store

log = logging.getLogger(__name__)

TICK_S = 0.25
EMPTY_FILE_WAIT_S = 30  # an empty file is usually a download that hasn't started
LOCKED_GIVE_UP_S = 600
FOLDER_CHECK_S = 5
HOUSEKEEPING_S = 3600


@dataclass
class Waiting:
    sig: Signature | None
    steady_since: float
    first_seen: float


def in_quiet_hours(now: clock, start: str, end: str) -> bool:
    a, b = clock.fromisoformat(start), clock.fromisoformat(end)
    return a <= now < b if a <= b else now >= a or now < b


class _Handler(FileSystemEventHandler):
    def __init__(self, enqueue: Callable[[str], None]) -> None:
        self._enqueue = enqueue

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory or event.event_type not in ("created", "modified", "moved", "closed"):
            return
        # A finished download usually shows up as a rename, so use the new name.
        path = event.dest_path if event.event_type == "moved" else event.src_path
        if path:
            self._enqueue(os.fsdecode(path))


class Watcher:
    def __init__(self) -> None:
        self._queue: dict[str, Waiting] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._observers: dict[int, tuple[tuple[str, bool], Any]] = {}
        self._folders: list[WatchedFolder] = []
        self._problems: dict[int, str] = {}
        self._last_sweep: dict[int, float] = {}
        self._refresh = threading.Event()
        self._prefs = store.get_preferences()

    # --- lifecycle

    def start(self) -> None:
        organiser.recover()
        self._sync_folders()
        for path in store.get_setting("held_files", []):
            self.enqueue(path)
        store.set_setting("held_files", [])
        self._thread = threading.Thread(target=self._run, name="watcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)
        for _, observer in self._observers.values():
            observer.stop()
        # Files that arrived while paused are picked up again next time.
        with self._lock:
            store.set_setting("held_files", list(self._queue))

    def reload(self) -> None:
        """Call after folders or preferences change."""
        self._refresh.set()

    # --- state

    def paused(self) -> dict[str, Any] | None:
        value: dict[str, Any] | None = store.get_setting("paused")
        if not value:
            return None
        until = value.get("until")
        if until and datetime.fromisoformat(until) <= datetime.now(UTC):
            store.set_setting("paused", None)
            return None
        return value

    def pause(self, minutes: int | None) -> None:
        until = datetime.now(UTC) + timedelta(minutes=minutes) if minutes else None
        store.set_setting("paused", {"until": until.isoformat() if until else None})

    def resume(self) -> None:
        store.set_setting("paused", None)

    def quiet(self) -> bool:
        q = self._prefs.quiet_hours
        return q.enabled and in_quiet_hours(datetime.now().time(), q.start, q.end)

    def state(self) -> dict[str, Any]:
        with self._lock:
            waiting = list(self._queue)
        put_back = organiser.set_aside(waiting[:200])
        waiting = [p for p in waiting if p not in put_back]
        return {
            "paused": self.paused(),
            "quiet": self.quiet(),
            "waiting": [Path(p).name for p in waiting[:20]],
            "waiting_count": len(waiting),
            "folder_problems": {str(k): v for k, v in self._problems.items()},
        }

    # --- queue

    def _folder_for(self, path: Path) -> WatchedFolder | None:
        """The most specific watched folder that covers this file."""
        covering = [
            f
            for f in self._folders
            if f.enabled and scope.allowed_in(_expand(f.path), f.recursive, path)
        ]
        return max(covering, key=lambda f: len(f.path), default=None)

    def enqueue(self, raw: str) -> None:
        path = Path(raw)
        if scope.is_unfinished(path) or scope.is_ignored_file(path) or not self._folder_for(path):
            return
        now = time.monotonic()
        with self._lock:
            self._queue.setdefault(raw, Waiting(None, now, now))

    def _run(self) -> None:
        next_folders = next_housekeeping = 0.0
        while not self._stop.wait(TICK_S):
            try:
                now = time.monotonic()
                if self._refresh.is_set() or now >= next_folders:
                    self._refresh.clear()
                    self._prefs = store.get_preferences()
                    self._sync_folders()
                    next_folders = now + FOLDER_CHECK_S
                if now >= next_housekeeping:
                    if self._prefs.bin_days:
                        organiser.empty_bin(self._prefs.bin_days)
                    next_housekeeping = now + HOUSEKEEPING_S
                if self.paused() or self.quiet():
                    continue
                self._sweep_due(now)
                self._work(now)
            except Exception as e:
                log.exception("The watcher hit an error")
                store.record_error("Watcher error", store.explain(e))
                self._stop.wait(2)

    def _ready(self, raw: str, item: Waiting, now: float) -> bool | None:
        """True when complete, None when it should be forgotten."""
        path = Path(raw)
        if scope.is_unfinished(path):
            item.steady_since = now
            return False
        try:
            sig = signature(path)
        except OSError:
            return None
        if sig != item.sig:
            item.sig, item.steady_since = sig, now
            return False
        steady = now - item.steady_since
        if steady < (self._prefs.settle_seconds if sig.size else EMPTY_FILE_WAIT_S):
            return False
        try:
            with open(path, "rb"):
                return True
        except OSError as e:  # still open in another program, on Windows
            if now - item.first_seen > LOCKED_GIVE_UP_S:
                store.record_error("File is in use", store.explain(e), raw)
                return None
            return False

    def _work(self, now: float) -> None:
        with self._lock:
            items = list(self._queue.items())
        batch = organiser.new_id()
        for raw, item in items:
            if self._stop.is_set():
                return
            ready = self._ready(raw, item, now)
            if ready is False:
                continue
            with self._lock:
                self._queue.pop(raw, None)
            if ready:
                self._process(Path(raw), "watch", batch)

    def _process(self, path: Path, trigger: str, batch: str) -> None:
        folder = self._folder_for(path)
        if not folder:
            return
        try:
            with organiser.disk_lock:
                organiser.execute(organiser.plan_file(path, folder.id), trigger, batch)
        except FileNotFoundError:
            pass
        except Exception as e:
            log.exception("Could not process %s", path)
            store.record_error("Could not process a file", store.explain(e), str(path))

    def _sweep_due(self, now: float) -> None:
        for folder in self._folders:
            if not folder.enabled or not folder.sweep_minutes or folder.id in self._problems:
                continue
            last = self._last_sweep.get(folder.id)
            if last is not None and now - last < folder.sweep_minutes * 60:
                continue
            self._last_sweep[folder.id] = now
            for path in scope.walk(_expand(folder.path), folder.recursive):
                self.enqueue(str(path))

    # --- folders

    def _sync_folders(self) -> None:
        with SessionLocal() as db:
            folders = list(db.scalars(select(WatchedFolder).order_by(WatchedFolder.id)))
        self._folders = folders
        problems: dict[int, str] = {}
        wanted: dict[int, tuple[str, bool]] = {}
        for folder in folders:
            path = _expand(folder.path)
            if not folder.enabled:
                continue
            if not path.is_dir():
                problems[folder.id] = "This folder can't be found right now"
                continue
            wanted[folder.id] = (str(path), folder.recursive)

        # Start the new watch before ending the old one. Stopping can take a second, and a
        # file that arrives in between would never be noticed.
        outdated = {
            folder_id: observer
            for folder_id, (key, observer) in self._observers.items()
            if wanted.get(folder_id) != key or not observer.is_alive()
        }
        for folder_id, key in wanted.items():
            if folder_id in self._observers and folder_id not in outdated:
                continue
            self._observers.pop(folder_id, None)
            try:
                self._observers[folder_id] = (key, self._observe(*key))
            except OSError as e:
                problems[folder_id] = f"Can't watch this folder: {store.explain(e)}"
        for folder_id, observer in outdated.items():
            if folder_id not in wanted:
                del self._observers[folder_id]
            observer.stop()
        self._problems = problems

    def _observe(self, path: str, recursive: bool) -> Any:
        handler = _Handler(self.enqueue)
        observer: Any = Observer()
        try:
            observer.schedule(handler, path, recursive=recursive)
            observer.start()
        except OSError as e:
            # Network drives and system watch limits: fall back to checking regularly.
            log.warning("Live watching failed for %s (%s); polling instead", path, e)
            observer = PollingObserver(timeout=10)
            observer.schedule(handler, path, recursive=recursive)
            observer.start()
        observer.name = f"observer-{Path(path).name}"
        return observer


def _expand(path: str) -> Path:
    return Path(os.path.expanduser(path))


def folder_path(folder: WatchedFolder) -> Path:
    return _expand(folder.path)
