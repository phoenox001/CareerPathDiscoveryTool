"""
Unit tests for application settings.
"""

import os
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from data_pipeline.config.settings import Settings, get_settings


class TestSettings:
    """Test Settings class."""

    def test_settings_loads_from_environment(self, monkeypatch):
        """Test that settings loads values from environment variables."""
        # Set environment variables
        monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost/testdb")
        monkeypatch.setenv("OPENAI_API_KEY", "test-api-key")
        monkeypatch.setenv("OPENAI_MODEL", "gpt-4o")
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")

        # Clear the cache to force reload
        get_settings.cache_clear()

        # Create settings
        settings = Settings()

        # Verify values from environment
        assert settings.database_url == "postgresql://user:pass@localhost/testdb"
        assert settings.openai_api_key == "test-api-key"
        assert settings.openai_model == "gpt-4o"
        assert settings.log_level == "DEBUG"

    def test_settings_default_values(self, monkeypatch):
        """Test that settings uses default values when not provided."""
        # Set only required fields
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")

        # Clear the cache
        get_settings.cache_clear()

        # Create settings
        settings = Settings()

        # Verify default values
        assert settings.openai_api_key == ""
        assert settings.openai_model == "gpt-4o-mini"
        assert settings.scrape_rate_limit == 2
        assert settings.scrape_timeout == 30
        assert settings.onet_data_dir == Path("./data/onet")
        assert settings.onet_match_threshold == 0.70
        assert settings.dedupe_threshold == 0.85
        assert settings.log_level == "INFO"

    def test_settings_required_database_url(self):
        """Test that database_url is required."""
        # Don't set DATABASE_URL
        with patch.dict(os.environ, {}, clear=True):
            # Clear the cache
            get_settings.cache_clear()

            # Should raise ValidationError for missing required field
            with pytest.raises(ValidationError):
                Settings()

    def test_settings_openai_api_key_optional(self, monkeypatch):
        """Test that openai_api_key has a default value."""
        # Set only required fields
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")

        # Clear the cache
        get_settings.cache_clear()

        # Create settings
        settings = Settings()

        # Should have empty string as default
        assert settings.openai_api_key == ""

    def test_settings_numeric_constraints(self, monkeypatch):
        """Test numeric field constraints."""
        # Set environment with valid values
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
        monkeypatch.setenv("ONET_MATCH_THRESHOLD", "0.8")
        monkeypatch.setenv("DEDUPE_THRESHOLD", "0.9")

        # Clear the cache
        get_settings.cache_clear()

        # Create settings
        settings = Settings()

        # Verify values
        assert settings.onet_match_threshold == 0.8
        assert settings.dedupe_threshold == 0.9

    def test_settings_threshold_range_validation(self, monkeypatch):
        """Test that thresholds must be between 0 and 1."""
        # Set invalid threshold
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
        monkeypatch.setenv("ONET_MATCH_THRESHOLD", "1.5")  # Invalid: > 1.0

        # Clear the cache
        get_settings.cache_clear()

        # Should raise ValidationError
        with pytest.raises(ValidationError):
            Settings()

    def test_settings_path_type_conversion(self, monkeypatch):
        """Test that onet_data_dir is converted to Path."""
        # Set environment
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
        monkeypatch.setenv("ONET_DATA_DIR", "/custom/path/to/onet")

        # Clear the cache
        get_settings.cache_clear()

        # Create settings
        settings = Settings()

        # Verify Path type
        assert isinstance(settings.onet_data_dir, Path)
        assert str(settings.onet_data_dir) == "/custom/path/to/onet"

    def test_settings_case_insensitive(self, monkeypatch):
        """Test that environment variable names are case insensitive."""
        # Set environment with different case
        monkeypatch.setenv("database_url", "sqlite:///test.db")
        monkeypatch.setenv("openai_api_key", "test-key")
        monkeypatch.setenv("LOG_LEVEL", "warning")

        # Clear the cache
        get_settings.cache_clear()

        # Create settings
        settings = Settings()

        # Should work with case-insensitive matching
        assert settings.database_url == "sqlite:///test.db"
        assert settings.openai_api_key == "test-key"
        assert settings.log_level == "warning"

    def test_settings_extra_fields_ignored(self, monkeypatch):
        """Test that extra environment variables are ignored."""
        # Set environment with extra fields
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
        monkeypatch.setenv("UNKNOWN_FIELD", "some_value")

        # Clear the cache
        get_settings.cache_clear()

        # Should not raise error (extra='ignore')
        settings = Settings()
        assert settings.database_url == "sqlite:///test.db"

    def test_settings_integer_fields(self, monkeypatch):
        """Test integer field type conversion."""
        # Set environment
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
        monkeypatch.setenv("SCRAPE_RATE_LIMIT", "5")
        monkeypatch.setenv("SCRAPE_TIMEOUT", "60")

        # Clear the cache
        get_settings.cache_clear()

        # Create settings
        settings = Settings()

        # Verify integer types
        assert isinstance(settings.scrape_rate_limit, int)
        assert settings.scrape_rate_limit == 5
        assert isinstance(settings.scrape_timeout, int)
        assert settings.scrape_timeout == 60

    def test_settings_from_env_file(self, monkeypatch, tmp_path):
        """Test loading settings from .env file."""
        # Create temporary .env file
        env_file = tmp_path / ".env"
        env_file.write_text(
            "DATABASE_URL=postgresql://localhost/testdb\n"
            "OPENAI_API_KEY=env-file-key\n"
            "LOG_LEVEL=WARNING\n"
        )

        # Change to temp directory
        monkeypatch.chdir(tmp_path)

        # Clear the cache
        get_settings.cache_clear()

        # Create settings (should load from .env)
        settings = Settings()

        # Verify values from .env file
        assert settings.database_url == "postgresql://localhost/testdb"
        assert settings.openai_api_key == "env-file-key"
        assert settings.log_level == "WARNING"


class TestGetSettings:
    """Test get_settings function."""

    def test_get_settings_returns_settings_instance(self, monkeypatch):
        """Test that get_settings returns a Settings instance."""
        # Set required environment
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")

        # Clear the cache
        get_settings.cache_clear()

        # Get settings
        settings = get_settings()

        # Verify it's a Settings instance
        assert isinstance(settings, Settings)

    def test_get_settings_is_cached(self, monkeypatch):
        """Test that get_settings returns cached instance."""
        # Set required environment
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")

        # Clear the cache
        get_settings.cache_clear()

        # Get settings twice
        settings1 = get_settings()
        settings2 = get_settings()

        # Should return the same instance (cached)
        assert settings1 is settings2

    def test_get_settings_cache_clear(self, monkeypatch):
        """Test that cache can be cleared."""
        # Set required environment
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test1.db")

        # Clear the cache
        get_settings.cache_clear()

        # Get settings
        settings1 = get_settings()
        assert settings1.database_url == "sqlite:///test1.db"

        # Change environment and clear cache
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test2.db")
        get_settings.cache_clear()

        # Get settings again
        settings2 = get_settings()

        # Should have new value
        assert settings2.database_url == "sqlite:///test2.db"
        # Should be different instance
        assert settings1 is not settings2


class TestSettingsDescriptions:
    """Test that settings have proper descriptions."""

    def test_settings_field_descriptions(self, monkeypatch):
        """Test that fields have descriptions for documentation."""
        # Set required environment
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")

        # Clear the cache
        get_settings.cache_clear()

        # Create settings
        settings = Settings()

        # Get field info
        schema = Settings.model_json_schema()

        # Verify some descriptions exist
        assert "database_url" in schema["properties"]
        assert "openai_api_key" in schema["properties"]
        assert "log_level" in schema["properties"]

    def test_settings_model_config(self, monkeypatch):
        """Test that model config is correctly set."""
        # Set required environment
        monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")

        # Clear the cache
        get_settings.cache_clear()

        # Create settings
        settings = Settings()

        # Verify model config attributes
        config = settings.model_config
        assert config["env_file"] == ".env"
        assert config["env_file_encoding"] == "utf-8"
        assert config["case_sensitive"] is False
        assert config["extra"] == "ignore"
