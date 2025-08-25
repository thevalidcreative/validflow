import os
import shutil
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, List
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileSystemEvent

from app.core.db import SessionLocal
from app.models.rule import Rule
from app.core.config import settings
from app.crud.error_log import create_log
from app.models.error_log import ErrorCategory


STABILIZE_ATTEMPTS = 8          # total ~4s with 0.5s sleep
STABILIZE_SLEEP_S = 0.5
READ_TEXT_MAX_BYTES = 1_000_000  # 1 MB cap when scanning for contains_text
DELETE_RETRY = 5
DELETE_RETRY_SLEEP_S = 0.4


class FileHandler(FileSystemEventHandler):
    def __init__(self, watch_dir: str):
        self.watch_dir = watch_dir

    # Wait until file size stops changing; returns False if it disappears
    def _wait_for_stable(self, path: str) -> bool:
        last_size = -1
        for _ in range(STABILIZE_ATTEMPTS):
            if not os.path.exists(path):
                return False
            try:
                size = os.path.getsize(path)
            except OSError:
                time.sleep(STABILIZE_SLEEP_S)
                continue
            if size == last_size and size > 0:
                return True
            last_size = size
            time.sleep(STABILIZE_SLEEP_S)
        return os.path.exists(path)

    def on_created(self, event: FileSystemEvent):
        if event.is_directory:
            return
        file_path = str(event.src_path)
        try:
            # Stabilize the file before touching it
            if not self._wait_for_stable(file_path):
                return
            self.apply_rules(file_path)
        except Exception as e:
            self.log_error(
                error_name="WatcherError",
                message=str(e),
                file_path=file_path,
                stack_trace="",
            )

    def apply_rules(self, file_path: str):
        file_name = os.path.basename(file_path)

        try:
            file_size_kb = os.path.getsize(file_path) / 1024
        except FileNotFoundError:
            return
        except OSError as e:
            self.log_error(
                error_name="StatError",
                message=str(e),
                file_path=file_path,
                stack_trace="",
            )
            return

        with SessionLocal() as db:
            rules: list[Rule] = (
                db.query(Rule)
                .filter(Rule.enabled.is_(True))
                .order_by(Rule.priority)
                .all()
            )

            for rule in rules:
                # Defensive defaults and type checks
                conditions: Dict[str, Any] = rule.conditions or {}
                actions: Dict[str, Any] = rule.actions or {}

                try:
                    # Extensions (case-insensitive, no dot)
                    ext = Path(file_name).suffix.lower().lstrip(".")
                    exts: List[str] = conditions.get("extensions", [])
                    if not self.check_extension(ext, exts):
                        continue

                    # Name regex (compile safely)
                    name_regex = conditions.get("name_regex")
                    if name_regex:
                        try:
                            pattern = re.compile(str(name_regex))
                        except re.error as rex:
                            # Invalid pattern; log and skip this rule
                            self.log_error(
                                error_name="InvalidRegex",
                                message=f"{rex} for pattern {name_regex}",
                                file_path=file_path,
                                stack_trace="",
                            )
                            continue
                        if not pattern.search(file_name):
                            continue

                    # Contains text (read capped amount, tolerant to binary)
                    contains_text: Optional[str] = conditions.get(
                        "contains_text")
                    if contains_text:
                        try:
                            with open(file_path, "rb") as f:
                                chunk = f.read(READ_TEXT_MAX_BYTES)
                            try:
                                text = chunk.decode("utf-8", errors="ignore")
                            except Exception:
                                text = ""
                            if contains_text not in text:
                                continue
                        except Exception:
                            # If unreadable, skip rule rather than crash
                            continue

                    # Source path contains
                    source_contains = conditions.get("source_contains")
                    if source_contains and str(source_contains) not in file_path:
                        continue

                    # Size constraints (None-aware)
                    min_size = conditions.get("size_min_kb")
                    max_size = conditions.get("size_max_kb")
                    if min_size is not None and file_size_kb < float(min_size):
                        continue
                    if max_size is not None and file_size_kb > float(max_size):
                        continue

                    # Perform actions
                    if actions.get("delete"):
                        self._safe_delete(file_path)
                        print(f"🗑 Deleted {file_path}")
                    else:
                        dest_dir = str(actions.get("move_to")
                                       or self.watch_dir)
                        rename_template = str(actions.get(
                            "rename_template") or "{name}{ext}")
                        new_name = (
                            rename_template
                            .replace("{name}", Path(file_name).stem)
                            .replace("{ext}", Path(file_name).suffix)
                            .replace("{date}", datetime.now().strftime("%Y%m%d"))
                        )
                        dest_path = os.path.join(dest_dir, new_name)
                        self.move_file(file_path, dest_path)

                    if getattr(rule, "stop_on_match", False):
                        break

                except Exception as e:
                    self.log_error(
                        error_name="RuleProcessingError",
                        message=str(e),
                        file_path=file_path,
                        stack_trace="",
                    )

    def _safe_delete(self, path: str) -> None:
        for attempt in range(DELETE_RETRY):
            try:
                if os.path.exists(path):
                    os.remove(path)
                return
            except (PermissionError, OSError) as e:
                if attempt == DELETE_RETRY - 1:
                    self.log_error(
                        error_name="DeleteFailed",
                        message=str(e),
                        file_path=path,
                        stack_trace="",
                    )
                    return
                time.sleep(DELETE_RETRY_SLEEP_S)

    def check_extension(self, ext: str, exts: List[str]) -> bool:
        if exts:
            norm_exts = [e.lower().lstrip(".") for e in exts]
            return ext.lower().lstrip(".") in norm_exts
        return True

    def move_file(self, src: str, dest: str):
        dest_path = Path(dest)
        try:
            dest_path.parent.mkdir(parents=True, exist_ok=True)

            counter = 1
            final_dest = dest_path
            while final_dest.exists():
                final_dest = dest_path.parent / \
                    f"{dest_path.stem}({counter}){dest_path.suffix}"
                counter += 1

            for attempt in range(5):
                try:
                    shutil.move(src, final_dest)
                    print(f"✅ Moved {src} → {final_dest}")
                    break
                except (PermissionError, OSError) as e:
                    if attempt == 4:
                        self.log_error(
                            error_name="MoveFailed",
                            message=f"{e}",
                            file_path=src,
                            stack_trace="",
                        )
                        return
                    time.sleep(0.5)
        except Exception as e:
            self.log_error(
                error_name="MoveError",
                message=str(e),
                file_path=src,
                stack_trace="",
            )

    def log_error(
        self,
        error_name: str,
        category: ErrorCategory = ErrorCategory.SYSTEM,
        message: Optional[str] = None,
        file_path: Optional[str] = None,
        line_number: Optional[int] = None,
        stack_trace: Optional[str] = None,
    ):
        try:
            with SessionLocal() as db:
                create_log(
                    db=db,
                    error_name=error_name,
                    category=category,
                    message=message,
                    file_path=file_path,
                    line_number=line_number,
                    stack_trace=stack_trace,
                )
        except Exception as e:
            print(f"❌ Failed to log error: {e}")


def start_watcher():
    watch_dir = str(settings.watch_dir)
    os.makedirs(watch_dir, exist_ok=True)

    event_handler = FileHandler(watch_dir)
    observer = Observer()
    observer.schedule(event_handler, watch_dir, recursive=True)
    observer.start()
    print(f"👀 Watching directory: {watch_dir}")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    except Exception as e:
        # Catch-all to avoid silent crash of the main loop
        event_handler.log_error(
            error_name="WatcherLoopError",
            message=str(e),
            file_path=None,
            stack_trace="",
        )
        observer.stop()
    observer.join()
