import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

from app.core.config import get_settings
from app.core.errors import Unauthorized

_hasher = PasswordHasher()
# Verified against when the e-mail is unknown so login timing does not reveal which accounts exist.
_DUMMY_HASH = _hasher.hash("not-a-real-password")
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return _hasher.verify(hashed or _DUMMY_HASH, password) and hashed is not None
    except (Argon2Error, InvalidHashError):
        return False


def create_token(kind: Literal["access", "refresh"], user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    ttl = timedelta(minutes=s.access_token_minutes) if kind == "access" else timedelta(days=s.refresh_token_days)
    claims = {"sub": str(user_id), "sid": str(session_id), "typ": kind, "iat": now, "exp": now + ttl}
    return jwt.encode(claims, s.jwt_secret_key, algorithm=ALGORITHM)


def decode_token(token: str, kind: Literal["access", "refresh"]) -> tuple[uuid.UUID, uuid.UUID]:
    """Return (user_id, session_id)."""
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret_key,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub", "sid", "typ"]},
        )
        if claims["typ"] != kind:
            raise Unauthorized("Wrong token type.")
        return uuid.UUID(claims["sub"]), uuid.UUID(claims["sid"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise Unauthorized("Your session has expired. Please sign in again.") from exc
