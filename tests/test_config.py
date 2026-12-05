"""Tests for configuration module."""

import os
from unittest.mock import patch

from src.config import Config


def test_config_load_with_env():
    """Test config loads from environment variables."""
    with patch.dict(
        os.environ,
        {
            "OPENAI_API_KEY": "test-key-123",
            "MODEL_NAME": "gpt-4o-mini",
            "TEMPERATURE": "0.5",
            "MAX_TOKENS": "500",
        },
    ):
        config = Config.load()

        assert config.api_key == "test-key-123"
        assert config.model == "gpt-4o-mini"
        assert config.temperature == 0.5
        assert config.max_tokens == 500


def test_config_defaults():
    """Test config has sensible defaults."""
    config = Config.load()

    # Should not raise
    assert config.api_base is not None
    assert config.timeout > 0
    assert len(config.DEFAULT_MODELS) >= 2


def test_config_model_property():
    """Test model property getter and setter."""
    config = Config.load()

    initial_model = config.model
    assert initial_model is not None
    config.set_model("fast")
    assert "3.5-turbo" in config.model or config.model == "gpt-4o-mini"


def test_config_headers():
    """Test headers generation."""
    with patch.dict(
        os.environ,
        {
            "OPENAI_API_KEY": "test-api-key",
        },
    ):
        config = Config.load()
        headers = config.headers()

        assert "Authorization" in headers
        assert "Bearer test-api-key" in headers["Authorization"]
        assert headers.get("Content-Type") == "application/json"


def test_config_empty_api_key_handling():
    """Test that empty API key is handled gracefully."""
    with patch.dict(os.environ, {}, clear=True):
        config = Config.load()

        # Should be empty string when not set
        assert config.api_key == ""
