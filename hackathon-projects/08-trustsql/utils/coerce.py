"""Coerce LLM / JSON values to safe strings for text processing."""

from __future__ import annotations

import json
from typing import Any


def as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, dict):
        for key in ("text", "value", "name", "description", "filter", "gap", "reason"):
            if key in value and value[key] is not None:
                return as_str(value[key], default)
        return json.dumps(value, default=str)
    if isinstance(value, list):
        parts = [as_str(item) for item in value if item is not None]
        return ", ".join(p for p in parts if p) or default
    return str(value)


def as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        return [as_str(item) for item in value if as_str(item)]
    return [as_str(value)] if as_str(value) else []
