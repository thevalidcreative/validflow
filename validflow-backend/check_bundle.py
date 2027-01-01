"""Run the packaged engine the way the app does, against real files in a temporary folder.

uv run python check_bundle.py
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

BIN = Path(__file__).parent / "../validflow-frontend/src-tauri/bin"


def wait(what: str, check: Callable[[], Any], seconds: float = 20) -> Any:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := check():
            print("ok:", what)
            return result
        time.sleep(0.2)
    sys.exit(f"FAILED: {what}")


def main() -> None:
    engine = next(BIN.glob("start-*"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        home = Path(tmp).resolve()
        inbox, out = home / "Downloads", home / "Sorted"
        inbox.mkdir()
        env = os.environ | {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "VALIDFLOW_DATA_DIR": str(home / "data"),
            "VALIDFLOW_TOKEN": "check",
        }
        args = [str(engine), "--exit-with-parent"]
        pipe = subprocess.PIPE
        process = subprocess.Popen(args, env=env, stdin=pipe, stdout=pipe, text=True)
        assert process.stdin and process.stdout
        line = process.stdout.readline().strip()
        if not line.startswith("VALIDFLOW_PORT="):
            sys.exit(f"FAILED: the engine did not start: {line!r}")
        print("ok: started and reported its port")

        def call(method: str, path: str, body: Any = None) -> Any:
            request = urllib.request.Request(
                f"http://127.0.0.1:{line.removeprefix('VALIDFLOW_PORT=')}{path}",
                method=method,
                data=json.dumps(body).encode() if body is not None else None,
                headers={"Authorization": "Bearer check", "Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read() or "null")

        conditions = {
            "match": "all",
            "items": [{"field": "extension", "op": "in", "value": ["txt"]}],
        }
        actions = [
            {"type": "rename", "template": "{name} sorted{ext}"},
            {"type": "move", "to": str(out)},
        ]
        call("POST", "/rules", {"name": "Text", "conditions": conditions, "actions": actions})

        (inbox / "a.txt.part").write_text("hello", encoding="utf-8")
        (inbox / "a.txt.part").rename(inbox / "a.txt")
        sorted_file = out / "a sorted.txt"
        wait("a finished download was renamed and moved", sorted_file.exists)
        entry = wait("it is in the activity list", lambda: call("GET", "/activity")["entries"])
        call("POST", "/activity/undo", {"run_id": entry[0]["run_id"]})
        wait("undo put it back", (inbox / "a.txt").exists)
        assert (inbox / "a.txt").read_text(encoding="utf-8") == "hello"
        assert not sorted_file.exists()

        second = subprocess.run(args, env=env, input="", stdout=pipe, text=True, timeout=30)
        assert "VALIDFLOW_BUSY" in second.stdout, second.stdout
        print("ok: a second engine refuses to start")

        process.stdin.close()
        assert process.wait(timeout=20) == 0
        print("ok: it exits when the app does")


if __name__ == "__main__":
    main()
