import asyncio
from contextlib import suppress
from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import Field

from app.api.deps import CurrentUser, Db
from app.core.errors import AppError
from app.core.rate_limit import hit
from app.db.session import new_session
from app.schemas.auth import Language
from app.schemas.common import StrictInput
from app.services.auth.service import AuthService
from app.services.sarvam.client import SarvamService, get_sarvam
from app.services.voice.live import relay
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


@router.websocket("/live")
async def live(socket: WebSocket, sarvam: Sarvam):
    """The words while someone speaks. The first message is the access token, because browsers cannot send a header
    here, and because a cookie would let any website listen in. Then comes the sound, and "end" when it is over."""
    await socket.accept()
    try:
        async with asyncio.timeout(5):
            token = await socket.receive_text()
        await run_in_threadpool(_admit, token)
    except (WebSocketDisconnect, KeyError):  # KeyError: sound instead of a token
        return
    except (TimeoutError, AppError):
        await socket.close(1008)
        return
    complete = await relay(socket, sarvam)
    with suppress(RuntimeError):  # the app has already left
        await socket.close(1000 if complete else 1011)


def _admit(token: str) -> None:
    with new_session() as db:
        user = AuthService(db).authenticate(token)
        hit("voice", str(user.id), 20)


@router.post("/speak", response_class=Response, responses={200: {"content": {"audio/mpeg": {}}}})
def speak(data: SpeakIn, user: CurrentUser, sarvam: Sarvam):
    hit("voice", str(user.id), 20)
    return Response(sarvam.synthesize(data.text, data.language), media_type="audio/mpeg")


@router.get("/briefing")
def briefing(db: Db, user: CurrentUser, sarvam: Sarvam):
    hit("voice", str(user.id), 20)
    text, language = VoiceService(sarvam).briefing(db, user)
    return {"text": text, "language": language}
