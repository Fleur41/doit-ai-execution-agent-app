import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import ApiModel, StrictInput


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


class SpeakerName(StrictInput):
    speaker: str = Field(max_length=100)
    name: str = Field(max_length=60)
