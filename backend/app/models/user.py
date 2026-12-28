import uuid
from datetime import datetime, time

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Entity


class User(Entity):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(254), unique=True)  # always stored lower-cased
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(100))
    preferences: Mapped["UserPreference"] = relationship(cascade="all, delete-orphan", lazy="joined")


class UserPreference(Entity):
    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint("focus_minutes BETWEEN 5 AND 180", name="focus_minutes"),
        CheckConstraint("break_minutes BETWEEN 0 AND 60", name="break_minutes"),
        CheckConstraint("long_break_minutes BETWEEN 0 AND 60", name="long_break_minutes"),
        CheckConstraint("work_start < work_end", name="work_hours"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    language: Mapped[str] = mapped_column(String(8), default="en-IN")
    work_start: Mapped[time] = mapped_column(default=time(9))
    work_end: Mapped[time] = mapped_column(default=time(18))
    focus_minutes: Mapped[int] = mapped_column(default=25)
    break_minutes: Mapped[int] = mapped_column(default=5)
    long_break_minutes: Mapped[int] = mapped_column(default=15, server_default="15")  # after every fourth session
    auto_rounds: Mapped[bool] = mapped_column(default=False, server_default="false")  # breaks and sessions start alone
    voice_replies: Mapped[bool] = mapped_column(default=True)
    reminders_enabled: Mapped[bool] = mapped_column(default=True)
    max_daily_reminders: Mapped[int] = mapped_column(default=8)
    onboarded: Mapped[bool] = mapped_column(default=False)


class AuthSession(Entity):
    """One row per sign-in. Refresh tokens point here, so logout really revokes them."""

    __tablename__ = "auth_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]


class GoogleAccount(Entity):
    """The Google account a user connected. The refresh token is encrypted."""

    __tablename__ = "google_accounts"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    email: Mapped[str] = mapped_column(String(254))
    scopes: Mapped[str] = mapped_column(Text)
    refresh_token: Mapped[str] = mapped_column(Text)
