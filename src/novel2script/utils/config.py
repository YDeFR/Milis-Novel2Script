"""Configuration loading and management."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Optional

import yaml


def _resolve_env_vars(value: str) -> str:
    """Resolve ${ENV_VAR} patterns in a string value."""
    pattern = re.compile(r"\$\{(\w+)\}")
    return pattern.sub(lambda m: os.environ.get(m.group(1), ""), value)


def _resolve_dict_env_vars(data: dict) -> dict:
    """Recursively resolve env vars in a config dict."""
    result = {}
    for key, value in data.items():
        if isinstance(value, str):
            result[key] = _resolve_env_vars(value)
        elif isinstance(value, dict):
            result[key] = _resolve_dict_env_vars(value)
        elif isinstance(value, list):
            result[key] = [
                _resolve_env_vars(item) if isinstance(item, str) else item
                for item in value
            ]
        else:
            result[key] = value
    return result


def load_config(config_path: Optional[str] = None) -> dict[str, Any]:
    """Load configuration from a YAML file.

    Searches in order:
    1. Explicit config_path
    2. NOVEL2SCRIPT_CONFIG env var
    3. ./config.yaml
    4. ./config.example.yaml

    Resolves ${ENV_VAR} patterns in values.
    """
    if config_path is None:
        config_path = os.environ.get("NOVEL2SCRIPT_CONFIG")

    search_paths = []
    if config_path:
        search_paths.append(Path(config_path))

    search_paths.extend([
        Path("config.yaml"),
        Path("config.example.yaml"),
    ])

    for path in search_paths:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                raw_config = yaml.safe_load(f) or {}
            return _resolve_dict_env_vars(raw_config)

    # Return empty config with defaults if nothing found
    return {
        "llm": {
            "provider": "openai",
            "model": "gpt-4o",
            "temperature": 0.3,
            "max_tokens": 4096,
            "timeout": 120,
        },
        "rate_limit": {
            "enabled": True,
            "requests_per_minute": 30,
            "tokens_per_minute": 90000,
        },
        "pipeline": {
            "typo_check": {"enabled": True, "mode": "conservative", "min_confidence": 0.8},
        },
        "output": {"format": "yaml", "output_dir": "output", "save_intermediates": True},
        "checkpoint": {"enabled": True, "checkpoint_dir": "checkpoints"},
    }
