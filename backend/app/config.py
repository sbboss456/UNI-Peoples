"""Application settings, secret management, and safe runtime credential updates.

All API credentials are kept strictly on the backend (loaded from .env / environment
variables) and are NEVER serialized in full to frontend responses or logs.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import dotenv_values, set_key
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"
BACKEND_ENV_FILE = BACKEND_DIR / ".env"


def _resolve_env_file() -> Path:
    if BACKEND_ENV_FILE.exists():
        return BACKEND_ENV_FILE
    return DEFAULT_ENV_FILE


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(DEFAULT_ENV_FILE), str(BACKEND_ENV_FILE)),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_host: str = "127.0.0.1"
    app_port: int = 8000
    database_path: str = str(BACKEND_DIR / "data" / "outreach_agent.db")
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    data_retention_days: int = 90

    # LLM providers
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-haiku-latest"

    # Search providers
    google_cse_api_key: str = ""
    google_cse_cx: str = ""

    brave_search_api_key: str = ""

    bing_search_api_key: str = ""
    bing_search_endpoint: str = "https://api.bing.microsoft.com/v7.0/search"

    serper_api_key: str = ""

    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "UniNetworkingResearchAgent/1.0 (Educational Prospective Student Research)"

    github_token: str = ""
    youtube_api_key: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.database_path)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    global _settings
    # Re-load values from .env files into os.environ for newly updated keys
    for env_path in (DEFAULT_ENV_FILE, BACKEND_ENV_FILE):
        if env_path.exists():
            values = dotenv_values(env_path)
            for k, v in values.items():
                if v is not None:
                    os.environ[k] = v
    _settings = Settings()
    return _settings


def mask_secret(value: str | None) -> str:
    if not value:
        return ""
    clean = value.strip()
    if len(clean) <= 6:
        return "*" * len(clean)
    return f"{clean[:3]}{'•' * min(12, len(clean) - 6)}{clean[-3:]}"


ALLOWED_RUNTIME_KEYS: dict[str, tuple[str, bool]] = {
    # ENV_NAME: (settings_attr, is_secret)
    "GEMINI_API_KEY": ("gemini_api_key", True),
    "GEMINI_MODEL": ("gemini_model", False),
    "OPENAI_API_KEY": ("openai_api_key", True),
    "OPENAI_BASE_URL": ("openai_base_url", False),
    "OPENAI_MODEL": ("openai_model", False),
    "ANTHROPIC_API_KEY": ("anthropic_api_key", True),
    "ANTHROPIC_MODEL": ("anthropic_model", False),
    "GOOGLE_CSE_API_KEY": ("google_cse_api_key", True),
    "GOOGLE_CSE_CX": ("google_cse_cx", False),
    "BRAVE_SEARCH_API_KEY": ("brave_search_api_key", True),
    "BING_SEARCH_API_KEY": ("bing_search_api_key", True),
    "BING_SEARCH_ENDPOINT": ("bing_search_endpoint", False),
    "SERPER_API_KEY": ("serper_api_key", True),
    "REDDIT_CLIENT_ID": ("reddit_client_id", True),
    "REDDIT_CLIENT_SECRET": ("reddit_client_secret", True),
    "REDDIT_USER_AGENT": ("reddit_user_agent", False),
    "GITHUB_TOKEN": ("github_token", True),
    "YOUTUBE_API_KEY": ("youtube_api_key", True),
    "DATA_RETENTION_DAYS": ("data_retention_days", False),
}


def update_env_credentials(updates: dict[str, str]) -> Settings:
    """Persist approved integration credentials/settings to .env on the backend only."""
    env_file = _resolve_env_file()
    if not env_file.exists():
        env_file.write_text("# Local environment credentials (do not commit)\n", encoding="utf-8")
    for env_key, val in updates.items():
        if env_key not in ALLOWED_RUNTIME_KEYS:
            raise ValueError(f"Unsupported setting key: {env_key}")
        clean_val = str(val).strip()
        os.environ[env_key] = clean_val
        set_key(str(env_file), env_key, clean_val)
    return reload_settings()


class IntegrationKeyInfo(BaseModel):
    env_key: str
    configured: bool
    is_secret: bool
    masked_value: str
    value_preview: str | None = None
