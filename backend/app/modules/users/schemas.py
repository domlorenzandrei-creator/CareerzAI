import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserRead(BaseModel):
    """Public view of a user. Deliberately has no password/hash field."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None
    is_guest: bool
    expires_at: datetime | None
    created_at: datetime
