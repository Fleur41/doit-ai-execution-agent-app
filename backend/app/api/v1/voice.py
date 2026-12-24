from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile
from pydantic import Field

from app.api.deps import CurrentUser, Db
from app.core.rate_limit import hit
from app.schemas.auth import Language
from app.schemas.common import StrictInput
from app.services.sarvam.client import SarvamService, get_sarvam
from app.services.voice.service import MAX_AUDIO_BYTES, VoiceService

router = APIRouter(prefix="/voice", tags=["voice"])
Sarvam = Annotated[SarvamService, Depends(get_sarvam)]


class SpeakIn(StrictInput):
    text: str = Field(min_length=1, max_length=5000)
    language: Language = "en-IN"


@router.post("/transcribe")
def transcribe(user: CurrentUser, sarvam: Sarvam, audio: Annotated[UploadFile, File()]):
    hit("voice", str(user.id), 20)
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    text, language = VoiceService(sarvam).transcribe(data, audio.content_type or "")
    return {"text": text, "language": language}


@router.post("/speak", response_class=Response, responses={200: {"content": {"audio/mpeg": {}}}})
def speak(data: SpeakIn, user: CurrentUser, sarvam: Sarvam):
    hit("voice", str(user.id), 20)
    return Response(sarvam.synthesize(data.text, data.language), media_type="audio/mpeg")


@router.get("/briefing")
def briefing(db: Db, user: CurrentUser, sarvam: Sarvam):
    hit("voice", str(user.id), 20)
    text, language = VoiceService(sarvam).briefing(db, user)
    return {"text": text, "language": language}
