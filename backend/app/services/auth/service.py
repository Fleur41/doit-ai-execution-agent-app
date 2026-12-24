import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, Unauthorized
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.models import AuthSession, User, UserPreference
from app.schemas.auth import LoginIn, PreferencesIn, RegisterIn


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def register(self, data: RegisterIn) -> tuple[User, str, str]:
        user = User(
            email=data.email,
            full_name=data.full_name,
            password_hash=hash_password(data.password),
            preferences=UserPreference(timezone=data.timezone),
        )
        self.db.add(user)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise Conflict("An account with this email already exists.", code="email_taken") from exc
        return self._start_session(user)

    def login(self, data: LoginIn) -> tuple[User, str, str]:
        user = self.db.scalar(select(User).where(User.email == data.email))
        if not verify_password(data.password, user.password_hash if user else None) or user is None:
            raise Unauthorized("Incorrect email or password.", code="invalid_credentials")
        return self._start_session(user)

    def refresh(self, refresh_token: str) -> tuple[User, str]:
        user_id, session_id = decode_token(refresh_token, "refresh")
        return self._live_user(user_id, session_id), create_token("access", user_id, session_id)

    def authenticate(self, access_token: str) -> User:
        return self._live_user(*decode_token(access_token, "access"))

    def logout(self, refresh_token: str | None) -> None:
        if not refresh_token:
            return
        try:
            _, session_id = decode_token(refresh_token, "refresh")
        except Unauthorized:
            return
        if session := self.db.get(AuthSession, session_id):
            session.revoked_at = datetime.now(UTC)
            self.db.commit()

    def update_preferences(self, user: User, data: PreferencesIn) -> User:
        prefs = user.preferences
        for key, value in data.model_dump(exclude_none=True).items():
            setattr(prefs, key, value)
        if prefs.work_start >= prefs.work_end:
            raise AppError("Your work day must end after it starts.", code="invalid_work_hours")
        self.db.commit()
        return user

    def _start_session(self, user: User) -> tuple[User, str, str]:
        expires = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days)
        session = AuthSession(user_id=user.id, expires_at=expires)
        self.db.add(session)
        self.db.commit()
        return user, create_token("access", user.id, session.id), create_token("refresh", user.id, session.id)

    def _live_user(self, user_id: uuid.UUID, session_id: uuid.UUID) -> User:
        session = self.db.get(AuthSession, session_id)
        user = self.db.get(User, user_id)
        valid = (
            session and user and session.user_id == user_id
            and session.revoked_at is None and session.expires_at > datetime.now(UTC)
        )
        if not valid:
            raise Unauthorized("Your session has ended. Please sign in again.")
        return user  # type: ignore[return-value]
