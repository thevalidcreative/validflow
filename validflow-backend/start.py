"""Entry point of the engine the desktop app runs in the background."""

import json
import logging
import os
import socket
import sys
import threading
import urllib.request
from logging.handlers import RotatingFileHandler
from typing import IO

import uvicorn

from app.core.config import DEFAULT_PORT, settings


def set_up_logging() -> None:
    settings.log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        settings.log_dir / "validflow.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(
        handlers=[handler],
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    for noisy in ("uvicorn.access", "pypdf"):
        logging.getLogger(noisy).setLevel(logging.ERROR)


def single_instance() -> IO[str] | None:
    """Two engines on one database would race for the same files."""
    path = settings.data_dir / "engine.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+", encoding="utf-8")  # noqa: SIM115 - held until exit
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def old_engine_running() -> bool:
    """v1 never stopped its engine, so one can still be sorting files after an upgrade."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{DEFAULT_PORT}/status", timeout=1) as r:
            return json.load(r) == {"status": "success"}
    except (OSError, ValueError):
        return False


def listen() -> socket.socket:
    """Use the requested port exactly, or the usual one if it is free, or any other."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform != "win32":
        # A quick restart must not count the last run's closing connections as "in use".
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    requested = os.environ.get("VALIDFLOW_PORT")
    try:
        sock.bind(("127.0.0.1", int(requested or DEFAULT_PORT)))
    except OSError:
        if requested:
            raise
        sock.bind(("127.0.0.1", 0))
    sock.listen(128)  # so nothing is refused between printing the port and serving it
    return sock


def main() -> int:
    set_up_logging()
    lock = single_instance()
    if lock is None:
        logging.error("Another ValidFlow engine is already running")
        print("VALIDFLOW_BUSY", flush=True)
        return 3
    token = os.environ.get("VALIDFLOW_TOKEN")
    if not token:
        print("Set VALIDFLOW_TOKEN to a secret the app also knows", file=sys.stderr)
        return 2

    legacy = old_engine_running()
    from app.main import create_app
    from app.services.store import set_setting

    set_setting("old_engine_running", legacy)
    sock = listen()
    server = uvicorn.Server(uvicorn.Config(create_app(token), log_config=None))

    if "--exit-with-parent" in sys.argv:
        # The app holds our stdin open. It closes however the app ends, even in a crash.
        def wait_for_parent() -> None:
            try:
                while sys.stdin.buffer.read(1):
                    pass
            except (OSError, ValueError):
                pass
            server.should_exit = True

        threading.Thread(target=wait_for_parent, daemon=True).start()

    print(f"VALIDFLOW_PORT={sock.getsockname()[1]}", flush=True)
    server.run(sockets=[sock])
    lock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
