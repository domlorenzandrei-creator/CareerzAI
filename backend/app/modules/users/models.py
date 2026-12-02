from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.modules.profiles.models import CandidateProfile


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An account. Either registered (email + password) or a temporary guest (expires)."""

    __tablename__ = "users"
    __table_args__ = (
        # Emails are stored normalised to lower case, so the plain UNIQUE is case-insensitive.
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint(
            "(is_guest AND email IS NULL AND hashed_password IS NULL AND expires_at IS NOT NULL)"
            " OR "
            "(NOT is_guest AND email IS NOT NULL AND hashed_password IS NOT NULL"
            " AND expires_at IS NULL)",
            name="guest_or_registered",
        ),
        CheckConstraint("NOT (is_guest AND is_admin)", name="guest_not_admin"),
    )

    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    hashed_password: Mapped[str | None] = mapped_column(String(255))
    is_guest: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    # Granted only via the CLI (python -m app.scripts.make_admin); no API can set it.
    is_admin: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    expires_at: Mapped[datetime | None] = mapped_column(index=True)

    profile: Mapped[CandidateProfile | None] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} guest={self.is_guest}>"
