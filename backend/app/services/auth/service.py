import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, Unauthorized
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.models import AuthSession, User, UserPreference
from app.schemas.auth import LoginIn, PreferencesIn, RegisterIn
from app.services.google.client import GoogleService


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

    def change_password(self, user: User, access_token: str, current: str, new: str) -> None:
        """Whoever else is signed in to this account has to sign in again."""
        self._confirm(user, current)
        user.password_hash = hash_password(new)
        _, session_id = decode_token(access_token, "access")
        self.db.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user.id, AuthSession.id != session_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
        self.db.commit()

    def delete_account(self, user: User, password: str) -> None:
        """Everything goes with it: each table points to the user and is cleared by the database."""
        self._confirm(user, password)
        GoogleService(self.db, user).disconnect()  # also withdraws the permission at Google
        self.db.execute(delete(User).where(User.id == user.id))
        self.db.commit()

    @staticmethod
    def _confirm(user: User, password: str) -> None:
        # Not a 401: that would tell the apps that the sign-in has ended.
        if not verify_password(password, user.password_hash):
            raise AppError("That is not your current password.", code="wrong_password")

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
