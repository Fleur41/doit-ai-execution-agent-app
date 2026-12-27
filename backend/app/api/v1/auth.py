from fastapi import APIRouter, Cookie, Request, Response

from app.api.deps import AccessToken, CurrentUser, Db
from app.core.config import get_settings
from app.core.errors import Unauthorized
from app.core.rate_limit import hit
from app.schemas.auth import (
    DeleteAccountIn,
    LoginIn,
    PasswordIn,
    PreferencesIn,
    ProfileIn,
    RegisterIn,
    TokenOut,
    UserOut,
)
from app.services.auth.service import AuthService

router = APIRouter(tags=["auth"])
COOKIE = "doit_refresh"
COOKIE_PATH = "/api/v1/auth"


def _set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE, token, max_age=s.refresh_token_days * 86400, path=COOKIE_PATH,
        httponly=True, samesite="strict", secure=s.cookie_secure,
    )


@router.post("/auth/register", response_model=TokenOut, status_code=201)
def register(data: RegisterIn, request: Request, response: Response, db: Db):
    hit("register", request.client.host if request.client else "?", 20)
    user, access, refresh = AuthService(db).register(data)
    _set_cookie(response, refresh)
    return TokenOut(access_token=access, user=UserOut.model_validate(user))


@router.post("/auth/login", response_model=TokenOut)
def login(data: LoginIn, response: Response, db: Db):
    hit("login", data.email, 8)
    user, access, refresh = AuthService(db).login(data)
    _set_cookie(response, refresh)
    return TokenOut(access_token=access, user=UserOut.model_validate(user))


@router.post("/auth/refresh", response_model=TokenOut)
def refresh(db: Db, doit_refresh: str | None = Cookie(None)):
    if not doit_refresh:
        raise Unauthorized("Please sign in.")
    user, access = AuthService(db).refresh(doit_refresh)
    return TokenOut(access_token=access, user=UserOut.model_validate(user))


@router.post("/auth/logout", status_code=204)
def logout(response: Response, db: Db, doit_refresh: str | None = Cookie(None)):
    AuthService(db).logout(doit_refresh)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


@router.get("/users/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


@router.patch("/users/me", response_model=UserOut)
def update_profile(data: ProfileIn, user: CurrentUser, db: Db):
    user.full_name = data.full_name
    db.commit()
    return user


@router.patch("/users/me/preferences", response_model=UserOut)
def update_preferences(data: PreferencesIn, user: CurrentUser, db: Db):
    return AuthService(db).update_preferences(user, data)


@router.post("/users/me/password", status_code=204)
def change_password(data: PasswordIn, user: CurrentUser, token: AccessToken, db: Db):
    """Signs out every other device."""
    hit("password", str(user.id), 8, 600)
    AuthService(db).change_password(user, token, data.current_password, data.new_password)


@router.post("/users/me/delete", status_code=204)
def delete_account(data: DeleteAccountIn, user: CurrentUser, response: Response, db: Db):
    """Deletes the account and everything in it, for good."""
    hit("password", str(user.id), 8, 600)
    AuthService(db).delete_account(user, data.password)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
