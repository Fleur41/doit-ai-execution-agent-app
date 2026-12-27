"""Words on the screen while someone is still talking.

The phone or browser sends its microphone here (16 kHz, 16 bits, mono) and this passes it on to Sarvam, so that the key
never leaves the server. This is an extra: when it ends without `done`, the app sends the whole recording instead."""

import asyncio
import base64
import logging
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from sarvamai import RealtimeAudioInput, RealtimeEnd
from sarvamai.core.api_error import ApiError
from websockets.exceptions import WebSocketException

from app.core.errors import AppError
from app.services.sarvam.client import SarvamService

log = logging.getLogger("doit.live")

BYTES_PER_SECOND = 32_000
MAX_BYTES = 40 * BYTES_PER_SECOND  # the apps stop by themselves after 28 seconds
MAX_FRAME = 16_000  # what Sarvam takes at once
CONNECT_SECONDS = 5
QUIET_SECONDS = 10  # the microphone sends all the time, also when nobody speaks
FINISH_SECONDS = 5


class Lost(Exception):
    """The live words stop here. The reason is for the log."""


class Heard:
    """Speech comes in stretches, split where the speaker pauses. The last version of each one counts."""

    def __init__(self) -> None:
        self.parts: dict[int, str] = {}
        self.languages: dict[int, str | None] = {}
        self.open: set[int] = set()

    def take(self, event: Any, final: bool) -> None:
        self.parts[event.utterance_idx] = event.text.strip()
        self.languages[event.utterance_idx] = event.language
        (self.open.discard if final else self.open.add)(event.utterance_idx)

    @property
    def text(self) -> str:
        return " ".join(self.parts[i] for i in sorted(self.parts) if self.parts[i])

    @property
    def language(self) -> str | None:
        """Of the longest stretch: a short "OK" says little about the language."""
        longest = max(self.parts, key=lambda i: len(self.parts[i]), default=None)
        found = self.languages[longest] if longest is not None else None
        return "od-IN" if found == "or-IN" else found  # this service of Sarvam has its own code for Odia


async def relay(app: WebSocket, sarvam: SarvamService) -> bool:
    """True when everything that was said has reached the app."""
    heard = Heard()
    try:
        connection = sarvam.live()
        async with asyncio.timeout(CONNECT_SECONDS):
            upstream = await connection.__aenter__()
        try:
            async with asyncio.TaskGroup() as both:
                reading = both.create_task(_read(app, upstream, heard))
                await _forward(app, upstream)
                async with asyncio.timeout(FINISH_SECONDS):
                    await reading
        finally:
            await connection.__aexit__(None, None, None)
        if heard.open or not heard.text:
            return False
        await app.send_json({"text": heard.text, "language": heard.language, "done": True})
        return True
    except* (Lost, AppError, WebSocketDisconnect, WebSocketException, ApiError, OSError, RuntimeError) as group:
        # RuntimeError: writing to an app that has just left.
        log.info("live words stopped: %s", ", ".join(_reason(e) for e in group.exceptions))
    return False


def _reason(error: BaseException) -> str:
    if isinstance(error, BaseExceptionGroup):
        return ", ".join(_reason(e) for e in error.exceptions)
    return str(error) if isinstance(error, Lost) else type(error).__name__


async def _forward(app: WebSocket, upstream: Any) -> None:
    size = 0
    while True:
        async with asyncio.timeout(QUIET_SECONDS):
            message = await app.receive()
        if message["type"] == "websocket.disconnect":
            raise Lost("the app left")
        sound = message.get("bytes")
        if sound is None:  # the only text the app sends from here on is that the speaker is finished
            await upstream.send_realtime_end(RealtimeEnd())
            return
        size += len(sound)
        if size > MAX_BYTES:
            raise Lost("too long")
        for i in range(0, len(sound), MAX_FRAME):
            piece = base64.b64encode(sound[i : i + MAX_FRAME]).decode()
            await upstream.send_realtime_audio_input(RealtimeAudioInput(audio=piece))


async def _read(app: WebSocket, upstream: Any, heard: Heard) -> None:
    shown = ""
    async for event in upstream:
        kind = getattr(event, "event", "")
        if kind == "session.end":
            return
        if kind == "error" and event.is_fatal:
            raise Lost(f"Sarvam: {event.code}")
        if kind in ("transcript.partial", "transcript.final"):
            heard.take(event, final=kind == "transcript.final")
            if heard.text != shown:
                shown = heard.text
                await app.send_json({"text": shown, "language": None, "done": False})
    raise Lost("Sarvam closed the connection")
