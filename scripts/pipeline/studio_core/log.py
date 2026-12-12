from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from .jsonio import now_iso
from .secrets import known_secret_values

LOGGER_NAME = "studio"
_KEY_PATTERNS = [
    re.compile(r"(xi-api-key\s*[:=]\s*)\S+", re.IGNORECASE),
    re.compile(r"(api[_-]?key\s*[:=]\s*)\S+", re.IGNORECASE),
    re.compile(r"\bsk_[A-Za-z0-9]{16,}\b"),
]


def redact(text: str) -> str:
    for value in known_secret_values():
        text = text.replace(value, "[REDACTED]")
    for pattern in _KEY_PATTERNS:
        text = pattern.sub(lambda m: (m.group(1) if m.groups() else "") + "[REDACTED]", text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = ()
        return True


def get_logger(project_dir: Path | None = None, verbose: bool = False) -> logging.Logger:
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.DEBUG)
    if not any(getattr(h, "_studio_console", False) for h in logger.handlers):
        console = logging.StreamHandler()
        console.setLevel(logging.DEBUG if verbose else logging.INFO)
        console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        console.addFilter(RedactingFilter())
        console._studio_console = True  # type: ignore[attr-defined]
        logger.addHandler(console)
    if project_dir is not None:
        log_path = (project_dir / "logs" / "production.log").resolve()
        if not any(getattr(h, "baseFilename", None) == str(log_path) for h in logger.handlers):
            log_path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(log_path, encoding="utf-8")
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            file_handler.addFilter(RedactingFilter())
            logger.addHandler(file_handler)
    return logger


def redact_obj(value: Any) -> Any:
    """Redact every string inside a JSON-like structure (redacting serialized JSON could break its syntax)."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: redact_obj(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_obj(v) for v in value]
    return value


def event(project_dir: Path, kind: str, **data: Any) -> None:
    """Append a machine-readable event to logs/events.jsonl."""
    path = project_dir / "logs" / "events.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = redact_obj({"at": now_iso(), "event": kind, **data})
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
