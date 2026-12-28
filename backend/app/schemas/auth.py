import uuid
from datetime import time
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import AfterValidator, EmailStr, Field, StringConstraints

from app.schemas.common import ApiModel, StrictInput


def _timezone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("Unknown timezone")
    return value


Timezone = Annotated[str, AfterValidator(_timezone)]
Email = Annotated[EmailStr, AfterValidator(str.lower)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Language = Literal[
    "en-IN", "hi-IN", "bn-IN", "ta-IN", "te-IN", "gu-IN", "kn-IN", "ml-IN", "mr-IN", "pa-IN", "od-IN"
]


class RegisterIn(StrictInput):
    email: Email
    password: str = Field(min_length=10, max_length=128)
    full_name: Name
    timezone: Timezone = "UTC"


class LoginIn(StrictInput):
    email: Email
    password: str = Field(max_length=128)


class PasswordIn(StrictInput):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class DeleteAccountIn(StrictInput):
    password: str = Field(max_length=128)


class PreferencesOut(ApiModel):
    timezone: str
    language: str
    work_start: time
    work_end: time
    focus_minutes: int
    break_minutes: int
    long_break_minutes: int
    auto_rounds: bool
    voice_replies: bool
    reminders_enabled: bool
    max_daily_reminders: int
    onboarded: bool


class UserOut(ApiModel):
    id: uuid.UUID
    email: str
    full_name: str
    preferences: PreferencesOut


class TokenOut(ApiModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ProfileIn(StrictInput):
    full_name: Name


class PreferencesIn(StrictInput):
    timezone: Timezone | None = None
    language: Language | None = None
    work_start: time | None = None
    work_end: time | None = None
    focus_minutes: int | None = Field(None, ge=5, le=180)
    break_minutes: int | None = Field(None, ge=0, le=60)
    long_break_minutes: int | None = Field(None, ge=0, le=60)
    auto_rounds: bool | None = None
    voice_replies: bool | None = None
    reminders_enabled: bool | None = None
    max_daily_reminders: int | None = Field(None, ge=0, le=50)
    onboarded: bool | None = None
