"""Helpers for extracting CRAFT data connection slugs from discovery payloads."""
from __future__ import annotations

import json
from typing import Any


SLUG_KEYS = (
    "slug",
    "connection_slug",
    "connection",
    "connection_name",
    "name",
    "id",
)


def extract_connection_candidates(payload: Any) -> list[dict[str, str]]:
    """Return likely data connection records from a CRAFT list_data_connections payload."""
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            slug = _first_string(node, SLUG_KEYS)
            if slug and slug not in seen and _looks_like_connection_record(node):
                seen.add(slug)
                candidates.append(
                    {
                        "slug": slug,
                        "name": _first_string(node, ("display_name", "title", "label", "name")) or slug,
                        "description": _first_string(node, ("description", "details", "summary")) or "",
                        "raw": json.dumps(node, default=str)[:1200],
                    }
                )
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, str):
            parsed = _try_json(node)
            if parsed is not None:
                visit(parsed)

    visit(payload)
    return candidates


def choose_connection_candidate(candidates: list[dict[str, str]]) -> dict[str, str] | None:
    """Pick the most likely biomedical connection, or the only candidate if unambiguous."""
    if not candidates:
        return None
    scored = sorted(candidates, key=_biomed_score, reverse=True)
    if _biomed_score(scored[0]) > 0:
        return scored[0]
    if len(candidates) == 1:
        return candidates[0]
    return None


def choose_connection_for_dataset(
    candidates: list[dict[str, str]], dataset_alias: str
) -> dict[str, str] | None:
    alias = dataset_alias.upper()
    terms = {
        "IDC": ("IDC",),
        "PANCANCER_ATLAS_1": ("PANCANCER_ATLAS_1", "PANCANCER", "ATLAS"),
    }.get(alias, (alias,))
    scored = sorted(
        candidates,
        key=lambda candidate: _term_score(candidate, terms),
        reverse=True,
    )
    if scored and _term_score(scored[0], terms) > 0:
        return scored[0]
    return None


def metadata_is_resolved(payload: Any) -> bool:
    """Return True when a get_schema payload contains a real metadata object."""
    if not isinstance(payload, dict):
        return False
    metadata = payload.get("metadata")
    if not isinstance(metadata, dict):
        return False
    return bool(metadata.get("fully_qualified_name") and metadata.get("type"))


def extract_schema_children(payload: Any) -> list[dict[str, str]]:
    """Extract child schemas from a database-level get_schema response."""
    if not isinstance(payload, dict):
        return []
    metadata = payload.get("metadata")
    if not isinstance(metadata, dict):
        return []

    schemas: list[dict[str, str]] = []
    for child in metadata.get("children") or []:
        if not isinstance(child, dict):
            continue
        child_type = str(child.get("type") or "").lower()
        fqn = child.get("fully_qualified_name")
        name = child.get("name")
        if not name or not fqn:
            continue
        if child_type and "schema" not in child_type:
            continue
        schemas.append(
            {
                "name": str(name),
                "fqn": str(fqn),
                "type": str(child.get("type") or ""),
                "description": str(child.get("description") or "")[:300],
            }
        )
    return schemas


def choose_schema_for_dataset(schemas: list[dict[str, str]], dataset_alias: str) -> dict[str, str] | None:
    """Pick the most demo-useful child schema for IDC or PanCancer."""
    if not schemas:
        return None
    alias = dataset_alias.upper()
    preferred_terms = {
        "IDC": ("IDC_V", "IDC"),
        "PANCANCER_ATLAS_1": ("PANCANCER_ATLAS_FILTERED", "FILTERED", "PANCANCER"),
    }.get(alias, (alias,))
    scored = sorted(
        schemas,
        key=lambda schema: _term_score(schema, preferred_terms),
        reverse=True,
    )
    if _term_score(scored[0], preferred_terms) > 0:
        return scored[0]
    if len(schemas) == 1:
        return schemas[0]
    return None


def preview_payload(payload: Any, *, max_chars: int = 5000) -> str:
    if isinstance(payload, str):
        return payload[:max_chars]
    return json.dumps(payload, indent=2, default=str)[:max_chars]


def _first_string(node: dict, keys: tuple[str, ...]) -> str | None:
    lowered = {str(key).lower(): value for key, value in node.items()}
    for key in keys:
        value = lowered.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _looks_like_connection_record(node: dict) -> bool:
    keys = {str(key).lower() for key in node.keys()}
    if "slug" in keys and "name" in keys and ({"status", "description"} & keys):
        return True
    if keys & {"connection_slug", "connection_name", "datasource_id", "database_name"}:
        return True
    node_type = str(node.get("type") or node.get("kind") or "").lower()
    if "connection" in node_type or "datasource" in node_type or node_type in {"snowflake", "bigquery"}:
        return True
    text = json.dumps(node, default=str).lower()
    return "connection" in text and any(key in keys for key in SLUG_KEYS)


def _biomed_score(candidate: dict[str, str]) -> int:
    text = " ".join(str(value) for value in candidate.values()).upper()
    return sum(term in text for term in ("IDC", "PANCANCER", "CANCER", "ATLAS"))


def _term_score(candidate: dict[str, str], terms: tuple[str, ...]) -> int:
    text = " ".join(str(value) for value in candidate.values()).upper()
    return sum(term.upper() in text for term in terms)


def _try_json(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None
