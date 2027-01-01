"""Bundle the engine into the single file that Tauri ships beside the app."""

import platform
import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).parent


def target_triple() -> str:
    arm = platform.machine().lower() in ("arm64", "aarch64")
    arch = "aarch64" if arm else "x86_64"
    suffix = {"win32": "pc-windows-msvc", "darwin": "apple-darwin", "linux": "unknown-linux-gnu"}
    return f"{arch}-{suffix[sys.platform]}"


PyInstaller.__main__.run(
    [
        "--onefile",
        "--noconfirm",
        "--noconsole",
        "--distpath", str(ROOT / "../validflow-frontend/src-tauri/bin"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
        "--name", f"start-{target_triple()}",
        str(ROOT / "start.py"),
    ]
)  # fmt: skip
