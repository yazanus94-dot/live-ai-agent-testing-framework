"""Configuration management for the testing framework."""

import os
from typing import Dict


class Config:
    """Central configuration manager with environment-based defaults."""

    DEFAULT_MODELS = {
        "default": "gpt-4o-mini",
        "fast": "gpt-3.5-turbo",
        "powerful": "gpt-4o",
        "vision": "gpt-4o-mini",
    }

    DEFAULT_API_BASES = {
        "default": os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1"),
        "azure": None if not os.getenv("AZURE_ENDPOINT") else os.getenv("AZURE_ENDPOINT").rstrip("/") + "/openai/deployments/{deploy_name}",
    }

    DEFAULT_HEADERS = {
        "Authorization": f"Bearer {os.getenv('OPENAI_API_KEY', '')}",
        "Content-Type": "application/json",
    }

    def __init__(self) -> None:
        self._api_key = os.getenv("OPENAI_API_KEY", "")
        self._api_base = os.getenv("OPENAI_API_BASE", self.DEFAULT_API_BASES["default"])
        self._model = os.getenv("MODEL_NAME", self.DEFAULT_MODELS["default"])
        self.temperature = float(os.getenv("TEMPERATURE", "0.7"))
        self.max_tokens = int(os.getenv("MAX_TOKENS", "256"))
        self.timeout = int(os.getenv("TIMEOUT", "120"))

    @classmethod
    def load(cls) -> "Config":
        """Load configuration from environment variables."""
        return cls()

    @property
    def api_key(self) -> str:
        """Get API key from environment."""
        return self._api_key

    @api_key.setter
    def api_key(self, value: str) -> None:
        """Set API key."""
        self._api_key = value

    @property
    def model(self) -> str:
        """Get current model name."""
        return self._model

    @model.setter
    def model(self, value: str) -> None:
        """Set model name."""
        self._model = value

    @property
    def api_base(self) -> str:
        """Get API base URL."""
        return self._api_base

    @api_base.setter
    def api_base(self, value: str) -> None:
        """Set API base URL."""
        self._api_base = value

    def headers(self) -> Dict[str, str]:
        """Get request headers."""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def set_model(self, name: str) -> None:
        """Set model by preset name."""
        if name in self.DEFAULT_MODELS:
            self.model = self.DEFAULT_MODELS[name]
