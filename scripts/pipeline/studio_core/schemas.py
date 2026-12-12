from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from datetime import date, datetime

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from .paths import SCHEMA_DIR, StudioError

# jsonschema only checks "date-time" when an optional extra is installed; check it with the stdlib instead.
_FORMATS = FormatChecker()


@_FORMATS.checks("date-time", raises=ValueError)
def _is_datetime(value: object) -> bool:
    if not isinstance(value, str):
        return True
    if "T" not in value or not (value.endswith("Z") or value[-6] in "+-"):
        raise ValueError("expected RFC 3339 date-time with timezone, e.g. 2026-12-12T12:00:00Z")
    datetime.fromisoformat(value)
    return True


@_FORMATS.checks("date", raises=ValueError)
def _is_date(value: object) -> bool:
    if isinstance(value, str):
        date.fromisoformat(value)
    return True


@lru_cache(maxsize=1)
def _load_all() -> tuple[dict[str, dict[str, Any]], Registry]:
    schemas: dict[str, dict[str, Any]] = {}
    for path in sorted(SCHEMA_DIR.glob("*.schema.json")):
        name = path.name.removesuffix(".schema.json")
        schemas[name] = json.loads(path.read_text(encoding="utf-8"))
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas.values()
    )
    return schemas, registry


def schema_names() -> list[str]:
    return sorted(_load_all()[0])


@lru_cache(maxsize=None)
def validator(name: str) -> Draft202012Validator:
    schemas, registry = _load_all()
    if name not in schemas:
        raise StudioError(f"Unknown schema '{name}'. Known: {', '.join(sorted(schemas))}")
    return Draft202012Validator(
        schemas[name],
        registry=registry,
        format_checker=_FORMATS,
    )


def _format_path(parts: Any) -> str:
    out = "$"
    for part in parts:
        out += f"[{part}]" if isinstance(part, int) else f".{part}"
    return out


def validate(instance: Any, name: str) -> list[str]:
    """Return human-readable error messages; empty list means valid."""
    errors = sorted(validator(name).iter_errors(instance), key=lambda e: (list(map(str, e.absolute_path)), e.message))
    messages = []
    for err in errors:
        message = err.message
        if len(message) > 240:
            message = message[:237] + "..."
        messages.append(f"{_format_path(err.absolute_path)}: {message}")
    return messages


def validate_file(path: Path, name: str) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [f"file not found: {path}"]
    except json.JSONDecodeError as exc:
        return [f"invalid JSON: line {exc.lineno} col {exc.colno}: {exc.msg}"]
    return validate(data, name)
