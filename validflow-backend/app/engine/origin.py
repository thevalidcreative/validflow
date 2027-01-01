"""Where a file was downloaded from, as recorded by the browser on the file itself."""

import os
import plistlib
import sys
from pathlib import Path


def _macos_xattr(path: Path, name: bytes) -> bytes | None:
    import ctypes
    import ctypes.util

    libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    getxattr = libc.getxattr
    getxattr.restype = ctypes.c_ssize_t
    getxattr.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int,
    ]  # fmt: skip
    raw = os.fsencode(path)
    size = getxattr(raw, name, None, 0, 0, 0)
    if size <= 0:
        return None
    buffer = ctypes.create_string_buffer(size)
    read = getxattr(raw, name, buffer, size, 0, 0)
    return buffer.raw[:read] if read > 0 else None


def origins(path: Path) -> list[str]:
    try:
        if sys.platform == "win32":
            with open(f"{path}:Zone.Identifier", encoding="utf-8", errors="ignore") as f:
                pairs = [line.strip().partition("=") for line in f]
            return [v for k, _, v in pairs if k in ("HostUrl", "ReferrerUrl") and v]
        if sys.platform == "darwin":
            raw = _macos_xattr(path, b"com.apple.metadata:kMDItemWhereFroms")
            return [u for u in plistlib.loads(raw) if isinstance(u, str) and u] if raw else []
        found = []
        for name in ("user.xdg.origin.url", "user.xdg.referrer.url"):
            try:
                found.append(os.getxattr(path, name).decode("utf-8", "ignore"))
            except OSError:
                continue
        return found
    except (OSError, ValueError, plistlib.InvalidFileException):
        return []
