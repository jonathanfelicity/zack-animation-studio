"""Secret lookup. Values are returned to callers but never logged or printed by this module."""
from __future__ import annotations

import os
import re

from .paths import ROOT

_ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def _read_dotenv() -> dict[str, str]:
    path = ROOT / ".env"
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _ENV_LINE.match(line)
        if not match:
            continue
        key, value = match.groups()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def get_secret(name: str) -> str | None:
    """Environment variable first, then the git-ignored .env file at the studio root."""
    value = os.environ.get(name)
    if value:
        return value
    return _read_dotenv().get(name) or None


def secret_source(name: str) -> str:
    if os.environ.get(name):
        return "environment"
    if _read_dotenv().get(name):
        return ".env file"
    return "not set"


def known_secret_values() -> list[str]:
    """Values to redact from logs: anything that looks like a credential in env or .env."""
    pattern = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)", re.IGNORECASE)
    values = [v for k, v in os.environ.items() if pattern.search(k) and v and len(v) >= 8]
    values += [v for k, v in _read_dotenv().items() if pattern.search(k) and v and len(v) >= 8]
    return sorted(set(values), key=len, reverse=True)
