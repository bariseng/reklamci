"""Application configuration via environment variables."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """App-wide settings loaded from .env or environment."""

    # Server
    app_title: str = "Icerik Fabrikasi"
    app_version: str = "0.1.0"
    host: str = "0.0.0.0"
    port: int = 8585
    debug: bool = True

    # Paths
    base_dir: Path = Path(".")
    data_dir: Path = Path("data")
    db_path: Path = Path("data/factory.db")

    # API Keys
    gemini_api_key: str = ""
    openai_api_key: str = ""
    xai_api_key: str = ""
    scrapecreators_api_key: str = ""

    # Pipeline defaults
    default_language: str = "tr"
    default_content_format: str = "mdx"
    max_concurrent_tasks: int = 1
    claude_timeout: int = 300

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "env_prefix": "CF_"}


def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
