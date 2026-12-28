from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Without the last one, an error about any setting prints the others next to it, keys and passwords included.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    environment: Literal["development", "test", "production"] = "development"
    database_url: str
    redis_url: str
    jwt_secret_key: str = Field(min_length=32)
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    log_level: str = "INFO"

    access_token_minutes: int = 15
    refresh_token_days: int = 14
    cookie_secure: bool = False

    # Sarvam AI. An empty key disables AI and voice; the app falls back to typed input + the basic planner.
    sarvam_api_key: str = ""
    sarvam_chat_model: str = "sarvam-105b"
    sarvam_vision_model: str = "gemma4"  # reads photos; sarvam-105b takes text only
    sarvam_stt_model: str = "saaras:v4"
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_timeout_seconds: int = 60
    sarvam_max_retries: int = 2

    # Google (Gmail and Calendar). Empty: the option to connect Google is not offered.
    google_client_id: str = ""
    google_client_secret: str = ""

    # Brave Search, for research on the whole web. Empty: DOIT looks things up in Wikipedia.
    search_api_key: str = ""

    agent_max_tool_calls: int = 10
    agent_history_messages: int = 12

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_url.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
