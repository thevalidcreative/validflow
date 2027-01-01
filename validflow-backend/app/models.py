from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Integer, String, Text
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def utcnow() -> datetime:
    """Naive UTC, which is what SQLite stores."""
    return datetime.now(UTC).replace(tzinfo=None)


def iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") + "Z" if value else None


class ErrorCategory(StrEnum):
    SYSTEM = "system"
    APPLICATION = "application"
    FILE = "file"
    DATABASE = "database"
    OTHER = "other"


class ErrorLog(Base):
    """Unchanged from v1, so old entries stay readable."""

    __tablename__ = "error_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    error_name: Mapped[str] = mapped_column(String(255))
    message: Mapped[str | None] = mapped_column(Text)
    category: Mapped[ErrorCategory] = mapped_column(
        SqlEnum(ErrorCategory), default=ErrorCategory.OTHER
    )
    file_path: Mapped[str | None] = mapped_column(String(1024))
    line_number: Mapped[int | None] = mapped_column(Integer)
    stack_trace: Mapped[str | None] = mapped_column(Text)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WatchedFolder(Base):
    __tablename__ = "watched_folders"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(String, unique=True)
    recursive: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # 0 = only react to new files. Age rules need a regular check to ever fire.
    sweep_minutes: Mapped[int] = mapped_column(Integer, default=0)


class Rule(Base):
    """Rules from v2 on.

    The v1 `rules` table is deliberately left alone. An old engine that is still
    running, or an older version reinstalled later, would read the new format as
    "match every file".
    """

    __tablename__ = "flow_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    stop_on_match: Mapped[bool] = mapped_column(Boolean, default=True)
    folder_ids: Mapped[list[int] | None] = mapped_column(JSON(none_as_null=True))
    conditions: Mapped[dict[str, Any]] = mapped_column(JSON)
    actions: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    match_count: Mapped[int] = mapped_column(Integer, default=0)
    last_matched_at: Mapped[datetime | None] = mapped_column(DateTime)
    legacy_id: Mapped[int | None] = mapped_column(Integer)


class Activity(Base):
    """One row per step. Written as `pending` before the disk is touched."""

    __tablename__ = "activity"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(String, index=True)  # one file's chain of steps
    batch_id: Mapped[str] = mapped_column(String, index=True)  # one click or watch event
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    trigger: Mapped[str] = mapped_column(String)
    rule_id: Mapped[int | None] = mapped_column(Integer)
    rule_name: Mapped[str | None] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)
    src: Mapped[str] = mapped_column(String)
    dst: Mapped[str | None] = mapped_column(String, index=True)
    bin_path: Mapped[str | None] = mapped_column(String)
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    dst_size: Mapped[int | None] = mapped_column(BigInteger)
    dst_mtime_ns: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String, default="pending", index=True)
    detail: Mapped[str | None] = mapped_column(Text)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime)


class FileMark(Base):
    """Which rules already handled the file now at `path`. This is what stops loops."""

    __tablename__ = "file_marks"

    path: Mapped[str] = mapped_column(String, primary_key=True)
    size: Mapped[int] = mapped_column(BigInteger)
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    rules: Mapped[list[str]] = mapped_column(JSON)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
