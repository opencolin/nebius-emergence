"""Application settings loaded from environment and mcp.json."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
_PLACEHOLDER_PROJECT_IDS = {"", "your-project-id-here", "YOUR_PROJECT_ID"}


def _expand_placeholders(value: Any) -> Any:
    """Replace ${CRAFT_PROJECT_SUFFIX} in config strings."""
    suffix = os.getenv("CRAFT_PROJECT_SUFFIX", "YOUR_PROJECT_SUFFIX")
    if isinstance(value, str):
        return value.replace("${CRAFT_PROJECT_SUFFIX}", suffix)
    if isinstance(value, dict):
        return {_expand_placeholders(k): _expand_placeholders(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand_placeholders(item) for item in value]
    return value


@dataclass
class CraftMCPConfig:
    url: str
    project_id: str
    client_id: str = "em-runtime-mcp"
    access_token: str | None = None


@dataclass
class Settings:
    nebius_api_key: str = ""
    nebius_model: str = "meta-llama/Meta-Llama-3.1-70B-Instruct"
    nebius_base_url: str = "https://api.tokenfactory.nebius.com/v1/"
    craft_access_token: str | None = None
    mcp_config_path: str = "mcp.json"
    offline_mode: bool = False
    confidence_green: int = 80
    confidence_yellow: int = 50
    max_validation_queries: int = 8
    validation_timeout_seconds: int = 30
    craft: CraftMCPConfig | None = None
    confidence_weights: dict[str, Any] = field(default_factory=dict)
    craft_connections: dict[str, Any] = field(default_factory=dict)
    data_policies: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, root: Path | None = None) -> Settings:
        base = root or ROOT
        mcp_path = base / os.getenv("MCP_CONFIG_PATH", "mcp.json")
        craft_cfg = _load_mcp_config(mcp_path)

        weights_path = base / "config" / "confidence_weights.yaml"
        connections_path = base / "config" / "craft_connections.yaml"
        policies_path = base / "config" / "data_policies.yaml"

        weights: dict[str, Any] = {}
        connections: dict[str, Any] = {}
        policies: dict[str, Any] = {}
        if weights_path.exists():
            weights = yaml.safe_load(weights_path.read_text()) or {}
        if connections_path.exists():
            connections = _expand_placeholders(yaml.safe_load(connections_path.read_text()) or {})
        if policies_path.exists():
            policies = yaml.safe_load(policies_path.read_text()) or {}

        offline = os.getenv("TRUSTSQL_OFFLINE_MODE", "false").lower() in ("1", "true", "yes")

        return cls(
            nebius_api_key=os.getenv("NEBIUS_API_KEY", ""),
            nebius_model=os.getenv("NEBIUS_MODEL", "meta-llama/Meta-Llama-3.1-70B-Instruct"),
            craft_access_token=os.getenv("CRAFT_ACCESS_TOKEN"),
            offline_mode=offline,
            craft=craft_cfg,
            confidence_weights=weights,
            craft_connections=connections,
            data_policies=policies,
        )


def _load_mcp_config(path: Path) -> CraftMCPConfig:
    env_project_id = os.getenv("CRAFT_PROJECT_ID", "")
    default_url = os.getenv("CRAFT_MCP_URL", "https://nebius.emergence.ai/mcp")

    if not path.exists():
        return CraftMCPConfig(
            url=default_url,
            project_id=env_project_id,
            access_token=os.getenv("CRAFT_ACCESS_TOKEN"),
        )
    data = json.loads(path.read_text())
    craft = data.get("mcpServers", {}).get("Craft", {})
    headers = craft.get("headers", {})
    project_id = headers.get("X-Project-ID", "")
    if project_id in _PLACEHOLDER_PROJECT_IDS:
        project_id = env_project_id
    return CraftMCPConfig(
        url=craft.get("url", default_url),
        project_id=project_id,
        client_id=craft.get("auth", {}).get("CLIENT_ID", "em-runtime-mcp"),
        access_token=os.getenv("CRAFT_ACCESS_TOKEN"),
    )


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings.load()
    return _settings
