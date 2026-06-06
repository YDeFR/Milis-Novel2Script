"""File I/O utilities for the pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml


def read_text(filepath: str | Path, encoding: str = "utf-8") -> str:
    """Read a text file."""
    with open(filepath, "r", encoding=encoding) as f:
        return f.read()


def write_text(filepath: str | Path, content: str, encoding: str = "utf-8") -> None:
    """Write a text file, creating parent directories if needed."""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding=encoding) as f:
        f.write(content)


def write_yaml(filepath: str | Path, data: Any) -> None:
    """Write data to a YAML file, creating parent directories if needed."""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(
            data,
            f,
            allow_unicode=True,
            default_flow_style=False,
            sort_keys=False,
            width=120,
        )


def read_yaml(filepath: str | Path) -> Any:
    """Read a YAML file."""
    with open(filepath, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def write_json(filepath: str | Path, data: Any, indent: int = 2) -> None:
    """Write data to a JSON file."""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)


def read_json(filepath: str | Path) -> Any:
    """Read a JSON file."""
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def ensure_dir(dirpath: str | Path) -> Path:
    """Ensure a directory exists, return Path."""
    path = Path(dirpath)
    path.mkdir(parents=True, exist_ok=True)
    return path


def list_files(directory: str | Path, pattern: str = "*") -> list[Path]:
    """List files in a directory matching a glob pattern."""
    return sorted(Path(directory).glob(pattern))
