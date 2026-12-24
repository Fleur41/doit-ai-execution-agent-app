import uuid
from datetime import datetime

from app.schemas.common import ApiModel


class RecordingOut(ApiModel):
    id: uuid.UUID
    title: str
    started_at: datetime
    seconds: int
    status: str
    minutes: str
    error: str | None


class RecordingDetail(RecordingOut):
    transcript: str
