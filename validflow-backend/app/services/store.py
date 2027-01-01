"""Small database helpers shared by the services."""

import logging
from typing import Any

from app.core.db import SessionLocal
from app.models import ErrorCategory, ErrorLog, Setting
from app.schemas import Preferences

log = logging.getLogger(__name__)


def get_setting(key: str, default: Any = None) -> Any:
    with SessionLocal() as db:
        row = db.get(Setting, key)
        return row.value if row else default


def set_setting(key: str, value: Any) -> None:
    with SessionLocal.begin() as db:
        db.merge(Setting(key=key, value=value))


def get_preferences() -> Preferences:
    return Preferences.model_validate(get_setting("preferences", {}))


def record_error(name: str, message: str, path: str | None = None) -> None:
    log.warning("%s: %s (%s)", name, message, path)
    try:
        with SessionLocal.begin() as db:
            db.add(
                ErrorLog(
                    error_name=name, message=message, file_path=path, category=ErrorCategory.FILE
                )
            )
    except Exception:
        log.exception("Could not store an error")


def explain(e: Exception) -> str:
    """An error in words a person can act on."""
    if isinstance(e, PermissionError):
        return "Permission denied, or another program has the file open"
    if isinstance(e, OSError) and e.strerror:
        return e.strerror
    return str(e) or type(e).__name__
