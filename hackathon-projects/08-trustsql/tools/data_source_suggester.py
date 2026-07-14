"""List CRAFT data connections and suggest matches for a business question."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from config.settings import get_settings
from tools.adapters import get_adapter
from utils.coerce import as_str


@dataclass
class DataSourceOption:
    slug: str
    name: str
    source_type: str
    description: str
    schema_fqn: str
    status: str = "ACTIVE"
    relevance_score: float = 0.0
    match_reasons: list[str] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        label = self.description or self.name
        return f"{label} ({self.source_type})"


# Keyword hints per connection slug prefix — extend in config/craft_connections.yaml
DEFAULT_HINTS: dict[str, list[str]] = {
    "thelook-ecommerce": [
        "ecommerce", "e-commerce", "order", "orders", "customer", "customers", "revenue",
        "product", "products", "cart", "retail", "sale", "thelook", "shipping", "inventory",
    ],
    "brazilian-e-commerce": [
        "brazil", "brazilian", "ecommerce", "e-commerce", "latin america", "retail",
    ],
    "crypto": [
        "crypto", "cryptocurrency", "bitcoin", "blockchain", "token", "ethereum", "defi",
        "wallet", "trading",
    ],
    "ga4": [
        "google analytics", "ga4", "web traffic", "session", "sessions", "pageview",
        "page view", "website", "marketing", "conversion",
    ],
    "github-repos": [
        "github", "repository", "repositories", "repo", "commit", "pull request", "issue",
        "open source", "code",
    ],
    "firebase": [
        "firebase", "mobile app", "mobile", "app analytics", "push notification",
    ],
    "pancancer-atlas": [
        "cancer", "genomics", "genomic", "oncology", "patient", "tumor", "clinical",
        "pan-cancer", "pancancer",
    ],
    "idc": [
        "idc", "market research", "market share", "industry", "forecast",
    ],
    "deps-dev-v1": [
        "dependency", "dependencies", "package", "npm", "pypi", "library", "version",
        "open source package",
    ],
}


def _slug_prefix(slug: str) -> str:
    return re.sub(r"-\d+$", "", slug.lower())


def _infer_schema_fqn(slug: str, description: str, yaml_cfg: dict[str, Any]) -> str:
    if yaml_cfg.get("schema_fqn"):
        return yaml_cfg["schema_fqn"]
    db = (description or slug).upper().replace("-", "_")
    if "THELOOK" in db:
        return "THELOOK_ECOMMERCE.THELOOK_ECOMMERCE"
    return f"{db}.{db}"


def _hints_for_slug(slug: str, yaml_cfg: dict[str, Any]) -> list[str]:
    custom = yaml_cfg.get("keywords") or yaml_cfg.get("hints") or []
    prefix = _slug_prefix(slug)
    return list(custom) + DEFAULT_HINTS.get(prefix, [])


def list_all_data_sources(refresh: bool = False) -> list[DataSourceOption]:
    """Return all known CRAFT connections (live list + yaml metadata)."""
    settings = get_settings()
    yaml_connections = settings.craft_connections.get("connections", {})
    options: list[DataSourceOption] = []
    seen: set[str] = set()

    try:
        from tools.mcp.craft_client import CraftMCPClient
        from tools.mcp import craft_tools

        client = CraftMCPClient()
        if client.is_available():
            for item in craft_tools.list_data_connections(client):
                slug = item.get("slug") or item.get("name", "")
                if not slug:
                    continue
                seen.add(slug)
                yaml_cfg = yaml_connections.get(slug, {})
                desc = item.get("description") or item.get("name") or slug
                options.append(
                    DataSourceOption(
                        slug=slug,
                        name=item.get("name", slug),
                        source_type=item.get("type", yaml_cfg.get("type", "snowflake")),
                        description=desc,
                        schema_fqn=_infer_schema_fqn(slug, desc, yaml_cfg),
                        status=item.get("status", "ACTIVE"),
                    )
                )
    except Exception:
        pass

    if not options:
        try:
            adapter = get_adapter()
            for conn in adapter.list_connections():
                slug = conn.slug
                seen.add(slug)
                yaml_cfg = yaml_connections.get(slug, {})
                desc = conn.database_fqn or conn.display_name or slug
                options.append(
                    DataSourceOption(
                        slug=slug,
                        name=conn.display_name,
                        source_type=yaml_cfg.get("type", "snowflake"),
                        description=desc,
                        schema_fqn=conn.schema_fqn or _infer_schema_fqn(slug, desc, yaml_cfg),
                        status="ACTIVE",
                    )
                )
        except Exception:
            pass

    for slug, cfg in yaml_connections.items():
        if slug in seen:
            continue
        options.append(
            DataSourceOption(
                slug=slug,
                name=cfg.get("display_name", slug),
                source_type=cfg.get("type", "snowflake"),
                description=cfg.get("database_fqn", cfg.get("display_name", slug)),
                schema_fqn=_infer_schema_fqn(slug, cfg.get("database_fqn", ""), cfg),
                status=cfg.get("status", "ACTIVE"),
            )
        )

    options.sort(key=lambda o: o.description.lower())
    return options


def suggest_data_sources(
    business_question: str,
    sources: list[DataSourceOption] | None = None,
    top_n: int = 3,
) -> list[DataSourceOption]:
    """Score and rank data sources for a natural-language business question."""
    if not business_question.strip():
        return []

    settings = get_settings()
    yaml_connections = settings.craft_connections.get("connections", {})
    all_sources = sources or list_all_data_sources()
    question = business_question.lower()
    tokens = set(re.findall(r"[a-z0-9]+", question))

    scored: list[DataSourceOption] = []
    for source in all_sources:
        yaml_cfg = yaml_connections.get(source.slug, {})
        hints = _hints_for_slug(source.slug, yaml_cfg)
        score = 0.0
        reasons: list[str] = []

        slug_prefix = _slug_prefix(source.slug)
        desc_lower = f"{source.description} {source.name} {slug_prefix}".lower()

        for hint in hints:
            hint_l = hint.lower()
            if hint_l in question:
                score += 3.0
                reasons.append(f"Question mentions '{hint}'")
            elif any(tok in hint_l.split() for tok in tokens if len(tok) > 3):
                score += 1.5
                reasons.append(f"Related term '{hint}'")

        for token in tokens:
            if len(token) > 4 and token in desc_lower:
                score += 1.0
                reasons.append(f"Matches source name '{token}'")

        if score > 0:
            scored.append(
                DataSourceOption(
                    slug=source.slug,
                    name=source.name,
                    source_type=source.source_type,
                    description=source.description,
                    schema_fqn=source.schema_fqn,
                    status=source.status,
                    relevance_score=score,
                    match_reasons=list(dict.fromkeys(reasons))[:4],
                )
            )

    scored.sort(key=lambda s: s.relevance_score, reverse=True)
    return scored[:top_n]


def format_source_catalog(sources: list[DataSourceOption]) -> str:
    lines = []
    for src in sources:
        lines.append(f"- **{src.display_name}** (`{src.slug}`) — schema `{src.schema_fqn}`")
    return "\n".join(lines)
