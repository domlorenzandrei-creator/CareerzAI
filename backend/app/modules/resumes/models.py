from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import str_enum


class ResumeFormat(StrEnum):
    PDF = "pdf"
    DOCX = "docx"


class ExtractionStatus(StrEnum):
    SUCCEEDED = "succeeded"  # text extracted; suggestions available
    NO_TEXT = "no_text"  # valid file without a text layer (e.g. scanned PDF; no OCR)
    FAILED = "failed"  # text extraction raised; file kept, no suggestions


class Resume(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A user's uploaded resume (one per user; uploading again replaces it).

    The file itself lives in private local storage under `storage_key`, a random name generated
    by the server and never derived from user input. The extracted text is NOT stored. Only the
    structured suggestions are kept, for the user to review. Deleted with the user (CASCADE).
    The stored file is removed by the service layer and by the orphan sweeper.
    """

    __tablename__ = "resumes"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint(r"storage_key ~ '^[0-9a-f]{32}\.(pdf|docx)$'", name="storage_key_format"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    storage_key: Mapped[str] = mapped_column(String(40), unique=True)
    # Sanitised display name only (basename, no control chars); never used to build paths.
    original_filename: Mapped[str] = mapped_column(String(120))
    file_format: Mapped[ResumeFormat] = mapped_column(str_enum(ResumeFormat, "file_format"))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int | None]
    extraction_status: Mapped[ExtractionStatus] = mapped_column(
        str_enum(ExtractionStatus, "extraction_status")
    )
    extraction_error: Mapped[str | None] = mapped_column(String(50))  # a code, never a message
    text_characters: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    suggestions: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    applied_at: Mapped[datetime | None]
