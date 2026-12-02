from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.jobs.schemas import JobSummary


class SavedJobRead(BaseModel):
    job: JobSummary
    saved_at: datetime
    available: bool = Field(description="False when the listing has since been unpublished")


class SavedJobPage(BaseModel):
    items: list[SavedJobRead]
    total: int
    limit: int
    offset: int
    notice: str | None = Field(default=None, description="Present when sample listings are shown")
