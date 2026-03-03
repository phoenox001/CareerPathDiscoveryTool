"""
Application settings using Pydantic Settings.
"""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables and .env file.
    """

    # Database
    database_url: str = Field(
        ...,
        description="PostgreSQL connection URL"
    )

    # Vertex AI
    vertex_project: str = Field(
        ...,
        description="GCP project ID for Vertex AI"
    )
    vertex_location: str = Field(
        default="us-central1",
        description="GCP region for Vertex AI"
    )
    vertex_model: str = Field(
        default="gemini-2.5-pro",
        description="Vertex AI Gemini model name"
    )
    google_application_credentials: Optional[str] = Field(
        default=None,
        description="Path to service account JSON key file"
    )

    # Scraping Configuration
    scrape_rate_limit: int = Field(
        default=2,
        description="Maximum requests per second when scraping"
    )
    scrape_timeout: int = Field(
        default=30,
        description="Timeout in seconds for scraping requests"
    )

    # O*NET Configuration
    onet_data_dir: Path = Field(
        default=Path("./data/onet"),
        description="Directory containing O*NET data files"
    )
    onet_match_threshold: float = Field(
        default=0.70,
        description="Minimum confidence threshold for O*NET matching",
        ge=0.0,
        le=1.0
    )

    # Matching & Deduplication
    dedupe_threshold: float = Field(
        default=0.85,
        description="Similarity threshold for deduplication",
        ge=0.0,
        le=1.0
    )

    # Logging
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)"
    )

    model_config = SettingsConfigDict(
        env_file=("data_pipeline/.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.

    Returns:
        Settings: Application settings
    """
    return Settings()  # type: ignore[call-arg]
