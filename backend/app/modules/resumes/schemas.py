"""Resume API shapes. Never include file paths, storage keys, raw file bytes or extracted text."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.modules.profiles.schemas import ProfileRead, ProfileSkillCreate, ProfileUpdate
from app.modules.resumes.models import ExtractionStatus, Resume, ResumeFormat
from app.shared.enums import CareerStage

REVIEW_NOTICE = (
    "Extracted information is an automatic suggestion, not verified fact. Nothing is added to "
    "your profile until you review it and call POST /api/v1/me/resume/apply."
)

_EXTRACTION_MESSAGES = {
    ExtractionStatus.SUCCEEDED: "Text extracted. Review the suggestions before applying them.",
    ExtractionStatus.NO_TEXT: "No selectable text was found (scanned or image-only document). "
    "OCR isn't supported; upload a text-based PDF or a DOCX to get suggestions.",
    ExtractionStatus.FAILED: "The file was stored, but its text couldn't be extracted.",
}


class ExtractionInfo(BaseModel):
    status: ExtractionStatus
    error_code: str | None
    message: str
    text_characters: int


class ResumeRead(BaseModel):
    id: uuid.UUID
    filename: str = Field(description="Sanitised original name, for display only")
    format: ResumeFormat
    content_type: str
    size_bytes: int
    page_count: int | None
    uploaded_at: datetime
    extraction: ExtractionInfo
    applied_at: datetime | None

    @classmethod
    def from_model(cls, resume: Resume) -> "ResumeRead":
        return cls(
            id=resume.id,
            filename=resume.original_filename,
            format=resume.file_format,
            content_type=resume.content_type,
            size_bytes=resume.size_bytes,
            page_count=resume.page_count,
            uploaded_at=resume.updated_at,
            extraction=ExtractionInfo(
                status=resume.extraction_status,
                error_code=resume.extraction_error,
                message=_EXTRACTION_MESSAGES[resume.extraction_status],
                text_characters=resume.text_characters,
            ),
            applied_at=resume.applied_at,
        )


class ExtractionReview(BaseModel):
    """Suggestions for the user to review/edit. Shape documented in resumes/parser.py."""

    status: ExtractionStatus
    notice: str = REVIEW_NOTICE
    suggestions: dict[str, Any] | None


class ResumeUploadResponse(BaseModel):
    replaced: bool = Field(description="True if this upload replaced a previous resume")
    resume: ResumeRead
    review: ExtractionReview


class ResumeApplyRequest(BaseModel):
    """User-approved values only. Every field is opt-in; nothing extracted is applied implicitly.

    - `profile`: same rules as PATCH /me/profile (only the fields you send are changed).
    - `skills`: added if not already in your profile; existing skills are never changed.
    - `career_stage`: required only if you don't have a profile yet (it will be created).
    """

    model_config = ConfigDict(extra="forbid")

    career_stage: CareerStage | None = None
    profile: ProfileUpdate | None = None
    skills: list[ProfileSkillCreate] = Field(default_factory=list, max_length=100)


class ResumeApplyResult(BaseModel):
    profile_created: bool
    applied_fields: list[str]
    skills_added: list[str]
    skills_already_present: list[str]
    profile: ProfileRead
