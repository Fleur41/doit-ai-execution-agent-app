import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Entity


class Commitment(Entity):
    """Something another person promised the user in a meeting."""

    __tablename__ = "commitments"
    __table_args__ = (Index("ix_commitments_user_done", "user_id", "done_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    person: Mapped[str] = mapped_column(String(100))
    what: Mapped[str] = mapped_column(String(200))
    quote: Mapped[str] = mapped_column(Text, default="")
    meeting: Mapped[str] = mapped_column(String(200), default="")
    due_at: Mapped[datetime | None]
    done_at: Mapped[datetime | None]
