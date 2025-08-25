from enum import Enum as PyEnum 
from sqlalchemy import String, Integer, DateTime, Text, Enum as SqlEnum, text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.db import Base


class ErrorCategory(str, PyEnum):
    SYSTEM = "system"
    APPLICATION = "application"
    FILE = "file"
    DATABASE = "database"
    OTHER = "other"


class ErrorLog(Base):
    __tablename__ = "error_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    error_name: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=True)
    category: Mapped[ErrorCategory] = mapped_column(
        SqlEnum(ErrorCategory), default=ErrorCategory.OTHER
    )
    file_path: Mapped[str] = mapped_column(String(1024), nullable=True)
    line_number: Mapped[int] = mapped_column(Integer, nullable=True)
    stack_trace: Mapped[str] = mapped_column(Text, nullable=True)
    timestamp: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
