"""Shared pytest fixtures providing an isolated temporary SQLite database per test."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import reload_settings
from app.db.database import init_db
from app.main import create_app


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_agent.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    # Ensure no ambient API keys interfere unless explicitly set by a test
    for key in [
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GOOGLE_CSE_API_KEY",
        "GOOGLE_CSE_CX",
        "BRAVE_SEARCH_API_KEY",
        "BING_SEARCH_API_KEY",
        "SERPER_API_KEY",
        "REDDIT_CLIENT_ID",
        "REDDIT_CLIENT_SECRET",
        "GITHUB_TOKEN",
        "YOUTUBE_API_KEY",
    ]:
        monkeypatch.setenv(key, "")
    settings = reload_settings()
    init_db(db_file)
    return settings, db_file


@pytest.fixture()
def client(isolated_env) -> TestClient:
    app = create_app()
    with TestClient(app) as tc:
        yield tc
