import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import ApiModel, StrictInput, Title


class RecordingOut(ApiModel):
    id: uuid.UUID
    title: str
    started_at: datetime
    seconds: int
    status: str
    minutes: str
    error: str | None


class SpeakerOut(ApiModel):
    name: str
    said: str


class RecordingDetail(RecordingOut):
    transcript: str
    speakers: list[SpeakerOut]


class RecordingEdit(StrictInput):
    title: Title | None = None
    minutes: str | None = Field(None, min_length=1, max_length=50_000)


class SpeakerName(StrictInput):
    speaker: str = Field(max_length=100)
    name: str = Field(max_length=60)
