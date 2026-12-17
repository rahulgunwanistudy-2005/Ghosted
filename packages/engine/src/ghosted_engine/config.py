"""Single place where configuration is read from the environment."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GHOSTED_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+asyncpg://localhost/ghosted"
    public_base_url: str = "http://localhost:8010"
    web_base_url: str = "http://localhost:5173"
    host: str = "127.0.0.1"
    port: int = 8010
    lab_host: str = "127.0.0.1"
    lab_port: int = 8100
    secret_key: SecretStr = SecretStr("")
    mime_encryption_key: SecretStr = SecretStr("")
    inbound_hmac_secret: SecretStr = SecretStr("")

    persona_domain: str = "fernhollow.example"
    persona_localpart: str = "buyer"

    llm_chain: str = "groq,openrouter,ollama"
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-20b"
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_model: str = "qwen/qwen-2.5-72b-instruct:free"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-2.5-flash"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    llm_timeout_s: float = 60.0
    adjudicate_batch_size: int = Field(default=1, ge=1, le=10)

    resend_api_key: SecretStr = SecretStr("")
    resend_from: str = ""

    seed_imap_host: str = "imap.gmail.com"
    seed_imap_user: str = ""
    seed_imap_password: SecretStr = SecretStr("")

    lab_base_url: str = "http://localhost:8100"
    lab_inbound_base_url: str = ""  # where Northwind posts replies; defaults to public_base_url
    lab_compression: float = Field(default=1080.0, gt=0)
    lab_bot_model: bool = False
    embedded_worker: bool = True

    http_timeout_s: float = 15.0
    raw_mime_retention_days: int = 30
    real_shop_cooldown_days: int = 7
    public_check_cooldown_hours: int = 24

    @property
    def llm_chain_list(self) -> list[str]:
        return [p.strip() for p in self.llm_chain.split(",") if p.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
