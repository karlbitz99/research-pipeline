"""Atomic artifacts, content hashes, and small filesystem safety boundaries."""

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class PipelineError(Exception):
    """An actionable error safe to show at the CLI."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".writing-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(value)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def write_json(path: Path, value: Any) -> None:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    write_text(path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PipelineError(f"Cannot read valid JSON: {path.name}") from exc


def read_record(path: Path, model: type[T]) -> T:
    try:
        return model.model_validate(read_json(path))
    except ValidationError as exc:
        errors = exc.errors(include_input=False, include_url=False)
        raise PipelineError(f"Invalid {path.name}: {errors}") from exc


def within(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise PipelineError("A declared path escapes its allowed directory.")
    return path


def safe_error(exc: Exception) -> str:
    text = str(exc) if isinstance(exc, PipelineError) else f"{type(exc).__name__}: operation failed"
    for key in ("HF_TOKEN", "SERPAPI_API_KEY"):
        secret = os.environ.get(key)
        if secret:
            text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"hf_[A-Za-z0-9]+", "[REDACTED]", text)
    return re.sub(r"(?i)(api_key|token)=([^&\s]+)", r"\1=[REDACTED]", text)[:1500]


def scrub(value: Any) -> Any:
    """Redact credentials from provider response metadata before recording it."""
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if k.lower() in {"api_key", "token", "authorization"} else scrub(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, str):
        return safe_error(PipelineError(value)) if any(
            marker in value for marker in ("hf_", "api_key=", "token=")
        ) or any(os.environ.get(k, "\0") in value for k in ("HF_TOKEN", "SERPAPI_API_KEY")) else value
    return value
