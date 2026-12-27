"""Recorded meetings and their minutes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.agents.execution_agent import ExecutionAgent
from app.api.deps import CurrentUser, Db
from app.core.errors import AppError
from app.core.rate_limit import hit
from app.models.enums import RecordingStatus
from app.schemas.agent import MessageOut
from app.schemas.common import AwareDatetime
from app.schemas.recordings import RecordingDetail, RecordingEdit, RecordingOut, SpeakerName
from app.services.recordings.service import RecordingService
from app.services.sarvam.client import SarvamService, get_sarvam

router = APIRouter(prefix="/recordings", tags=["recordings"])


def _service(db: Db, user: CurrentUser, sarvam: Annotated[SarvamService, Depends(get_sarvam)]) -> RecordingService:
    return RecordingService(db, user, sarvam)


Service = Annotated[RecordingService, Depends(_service)]


@router.post("", response_model=RecordingOut, status_code=201)
def add(
    service: Service,
    audio: Annotated[UploadFile, File()],
    client_id: Annotated[uuid.UUID, Form()],
    started_at: Annotated[AwareDatetime, Form()],
    seconds: Annotated[int, Form(ge=1)],
    title: Annotated[str, Form(max_length=200)] = "",
):
    hit("recording", str(service.user.id), 20, 3600)
    return service.add(
        audio.file, audio.content_type or "", audio.size or 0, client_id, title, started_at, seconds,
        audio.filename or "",
    )


@router.get("", response_model=list[RecordingOut])
def index(service: Service):
    return service.list()


@router.get("/{recording_id}", response_model=RecordingDetail)
def show(recording_id: uuid.UUID, service: Service):
    return service.get(recording_id)


@router.patch("/{recording_id}", response_model=RecordingOut)
def edit(recording_id: uuid.UUID, body: RecordingEdit, service: Service):
    return service.edit(recording_id, body.title, body.minutes)


@router.post("/{recording_id}/speakers", response_model=RecordingDetail)
def name_speaker(recording_id: uuid.UUID, body: SpeakerName, service: Service):
    return service.name_speaker(recording_id, body.speaker, body.name)


@router.post("/{recording_id}/follow-up", response_model=MessageOut)
def follow_up(recording_id: uuid.UUID, service: Service):
    """Turns what was promised in the meeting into suggestions in a new conversation."""
    hit("agent", str(service.user.id), 15)
    recording = service.get(recording_id)
    if recording.status != RecordingStatus.ready:
        raise AppError("The minutes are not ready yet.", code="not_ready")
    return ExecutionAgent(service.db, service.user, service.sarvam).follow_up(recording)


@router.delete("/{recording_id}", status_code=204)
def delete(recording_id: uuid.UUID, service: Service):
    service.delete(recording_id)
