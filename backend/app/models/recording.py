import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Entity
from app.services.recordings.speakers import Speaker, speakers


class Recording(Entity):
    """A recorded meeting: what was said, and the minutes. The audio itself is never stored."""

    __tablename__ = "recordings"
    __table_args__ = (
        UniqueConstraint("user_id", "client_id", name="uq_recordings_client"),  # a repeated upload is the same one
        Index("ix_recordings_user_started", "user_id", "started_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[uuid.UUID]
    title: Mapped[str] = mapped_column(String(200))
    started_at: Mapped[datetime]
    seconds: Mapped[int]
    status: Mapped[str] = mapped_column(String(12))
    job_id: Mapped[str] = mapped_column(String(100))
    transcript: Mapped[str] = mapped_column(Text, default="")
    minutes: Mapped[str] = mapped_column(Text, default="")
    drafted: Mapped[str | None] = mapped_column(Text)  # the minutes as DOIT wrote them, once the user corrected them
    error: Mapped[str | None] = mapped_column(String(300))
    claimed_at: Mapped[datetime | None]  # a worker is busy with it since then

    @property
    def speakers(self) -> list[Speaker]:
        return speakers(self.transcript)
