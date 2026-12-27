"""The only module that talks to Sarvam AI. Everything else sees plain Python types."""

import base64
import json
import logging
import re
import tempfile
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
from sarvamai import AsyncSarvamAI, SarvamAI
from sarvamai.core.api_error import ApiError

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ServiceUnavailable

log = logging.getLogger("doit.sarvam")

TTS_MAX_CHARS = 2500
# One conversational Bulbul v4 voice per language. Malayalam and Odia accept any persona.
VOICES = {
    "en-IN": "simran_en_conversation",
    "hi-IN": "simran_hi_conversation",
    "bn-IN": "roopa_bn_conversational",
    "gu-IN": "pooja_gu_conversational",
    "kn-IN": "chaitra_kn_conversation",
    "mr-IN": "ishita_mr_conversational",
    "pa-IN": "anand_pa_conversation",
    "ta-IN": "gokul_ta_narration",
    "te-IN": "kavitha_te_conversation",
    "ml-IN": "simran_hi_conversation",
    "od-IN": "simran_hi_conversation",
}


class AIUnavailable(ServiceUnavailable):
    code = "ai_unavailable"


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON from the model; validated by the tool, never trusted


@dataclass
class ChatResult:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)

    def as_message(self) -> dict[str, Any]:
        calls = [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
            for c in self.tool_calls
        ]
        return {"role": "assistant", "content": self.text, "tool_calls": calls}


class SarvamService:
    def __init__(self, http: httpx.Client | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.enabled = bool(self.settings.sarvam_api_key)
        self._sdk = (
            SarvamAI(
                api_subscription_key=self.settings.sarvam_api_key,
                timeout=self.settings.sarvam_timeout_seconds,
                httpx_client=http,
            )
            if self.enabled
            else None
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        schema: dict[str, Any] | None = None,
        max_tokens: int = 4096,
        reason: bool = True,
    ) -> ChatResult:
        extra: dict[str, Any] = {}
        if tools:
            extra |= {"tools": tools, "tool_choice": "auto"}
        if schema:
            extra["response_format"] = _format(schema)
        response = self._call(
            "chat",
            lambda sdk, options: sdk.chat.completions(
                model=self.settings.sarvam_chat_model, messages=messages, max_tokens=max_tokens,
                # Measured on sarvam-105b: with reasoning on, strict JSON came back broken or empty in 19 of 24
                # calls; with it off, 12 of 12 were good. Tool calling works well with reasoning.
                reasoning_effort="low" if reason and not schema else None, temperature=0.3,
                request_options=options, **extra,
            ),
        )
        return self._answer(response)

    def look(self, photo: bytes, mime: str, prompt: str, context: str, *, schema: dict[str, Any]) -> str:
        """What a photo shows, as JSON. The photo goes along inside the request; Sarvam takes no links."""
        url = f"data:{mime};base64,{base64.b64encode(photo).decode()}"
        parts = [{"type": "image_url", "image_url": {"url": url}}, {"type": "text", "text": context}]
        response = self._call(
            "photo",
            lambda sdk, options: sdk.chat.completions_v2(
                model=self.settings.sarvam_vision_model, max_tokens=4096, temperature=0.1,
                messages=[{"role": "system", "content": prompt}, {"role": "user", "content": parts}],
                response_format=_format(schema), request_options=options,
            ),
        )
        return self._answer(response).text

    @staticmethod
    def _answer(response: Any) -> ChatResult:
        if not response.choices:
            raise AIUnavailable("The assistant returned an empty answer.")
        choice = response.choices[0]
        calls = [
            ToolCall(c.id, c.function.name, c.function.arguments) for c in choice.message.tool_calls or []
        ]
        text = (choice.message.content or "").strip()
        if not calls and (not text or choice.finish_reason == "length"):
            # Reasoning can use up the token budget and leave nothing, or half a JSON document.
            raise AIUnavailable("The assistant's answer was cut short.")
        return ChatResult(text, calls)

    def transcribe(self, audio: bytes, mime: str, language: str = "unknown") -> tuple[str, str | None]:
        codec = mime.split(";")[0].strip().lower()
        name = "speech." + codec.rsplit("/", 1)[-1].removeprefix("x-")
        response = self._call(
            "stt",
            lambda sdk, options: sdk.speech_to_text.transcribe(
                file=(name, audio, codec), model=self.settings.sarvam_stt_model, mode="transcribe",
                language_code=language, request_options=options,
            ),
        )
        return response.transcript.strip(), response.language_code

    def live(self) -> Any:
        """A connection that turns speech into words while someone talks. Use it with `async with`."""
        if not self.enabled:
            raise AIUnavailable("Voice is not set up.")
        sdk = AsyncSarvamAI(api_subscription_key=self.settings.sarvam_api_key)
        return sdk.speech_to_text_realtime_streaming.connect(
            language_code="auto", model=self.settings.sarvam_stt_model, stream_type="balanced", sample_rate="16000",
        )

    def start_transcript(self, path: str) -> str:
        """Hands a long recording to Sarvam and returns the job's id. Speakers are told apart, not named."""

        def begin(sdk: SarvamAI, options: Any) -> str:
            job = sdk.speech_to_text_job.create_job(
                model=self.settings.sarvam_stt_model, mode="transcribe", language_code="unknown",
                with_diarization=True, request_options=options,
            )
            job.upload_files([path], timeout=90)
            job.start()
            return job.job_id

        def patiently(sdk: SarvamAI, options: Any) -> str:
            # The SDK does not retry its uploads to storage.
            for wait in (1, 3):
                try:
                    return begin(sdk, options)
                except httpx.ConnectError:
                    time.sleep(wait)
            return begin(sdk, options)

        return self._call("stt", patiently)

    def transcript(self, job_id: str) -> str | None:
        """What was said, one line per turn. None while Sarvam is still working."""

        def collect(sdk: SarvamAI, options: Any) -> str | None:
            job = sdk.speech_to_text_job.get_job(job_id)
            state = job.get_status().job_state.lower()
            if state == "failed":
                raise AppError("That recording could not be understood.", code="bad_audio")
            if state != "completed":
                return None
            if not job.get_file_results()["successful"]:
                raise AppError("That recording could not be understood.", code="bad_audio")
            with tempfile.TemporaryDirectory() as folder:
                job.download_outputs(folder)
                [file] = Path(folder).iterdir()
                data = json.loads(file.read_text())
            turns = (data.get("diarized_transcript") or {}).get("entries") or []
            lines = [f"Speaker {int(t['speaker_id']) + 1}: {t['transcript'].strip()}" for t in turns if t["transcript"]]
            return "\n".join(lines) or (data.get("transcript") or "").strip()

        return self._call("stt", collect)

    def synthesize(self, text: str, language: str) -> bytes:
        language = language if language in VOICES else "en-IN"
        extra = {"speaker": VOICES[language]} if self.settings.sarvam_tts_model == "bulbul:v4-flash" else {}
        response = self._call(
            "tts",
            lambda sdk, options: sdk.text_to_speech.convert(
                text=clip(text), language_code=language, model=self.settings.sarvam_tts_model,
                output_audio_codec="mp3", speech_sample_rate=24000, request_options=options, **extra,
            ),
        )
        if not response.audios:
            raise AIUnavailable("No audio was returned.", code="voice_unavailable")
        return base64.b64decode(response.audios[0])

    def _call(self, kind: str, request: Any) -> Any:
        code = "voice_unavailable" if kind in ("stt", "tts") else "ai_unavailable"
        if self._sdk is None:
            raise AIUnavailable("Sarvam AI is not configured on this server.", code=code)
        options = {
            "max_retries": self.settings.sarvam_max_retries,
            "timeout_in_seconds": self.settings.sarvam_timeout_seconds,
        }
        start, outcome = time.perf_counter(), "ok"
        try:
            return request(self._sdk, options)
        except ApiError as exc:
            outcome = f"http_{exc.status_code}"
            log.warning("sarvam error body: %s", str(exc.body)[:500])
            if kind == "stt" and exc.status_code in (400, 413, 422):
                raise AppError("That recording could not be understood. Please try again.", code="bad_audio") from exc
            if kind == "photo" and exc.status_code in (400, 413, 422):
                raise AppError("That photo could not be read. Please try another one.", code="bad_photo") from exc
            raise AIUnavailable("Sarvam AI is not available right now.", code=code) from exc
        except (httpx.HTTPError, json.JSONDecodeError, RuntimeError) as exc:  # RuntimeError: storage refused a file
            outcome = type(exc).__name__
            raise AIUnavailable("Sarvam AI is not reachable right now.", code=code) from exc
        finally:
            ms = round((time.perf_counter() - start) * 1000)
            log.info("sarvam call", extra={"ctx": {"kind": kind, "ms": ms, "outcome": outcome}})


def _format(schema: dict[str, Any]) -> dict[str, Any]:
    return {"type": "json_schema", "json_schema": {"name": "result", "schema": schema, "strict": True}}


def clip(text: str, limit: int = TTS_MAX_CHARS) -> str:
    """Strip Markdown and shorten at a sentence end, so speech never stops mid-word."""
    text = re.sub(r"[*_`#>|]+", "", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(mark) for mark in (". ", "। ", "? ", "! ", "\n"))
    return cut[: end + 1] if end > limit // 2 else cut.rsplit(" ", 1)[0]


@lru_cache
def get_sarvam() -> SarvamService:
    return SarvamService()
