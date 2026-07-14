"""Load CRAFT MCP configuration from mcp.json."""

from __future__ import annotations

import json
from pathlib import Path

from config.settings import CraftMCPConfig, ROOT, get_settings


def load_craft_mcp_config(path: Path | None = None) -> CraftMCPConfig:
    settings = get_settings()
    if settings.craft:
        return settings.craft
    mcp_path = path or ROOT / settings.mcp_config_path
    if not mcp_path.exists():
        raise FileNotFoundError(f"MCP config not found: {mcp_path}")
    data = json.loads(mcp_path.read_text())
    craft = data["mcpServers"]["Craft"]
    return CraftMCPConfig(
        url=craft["url"],
        project_id=craft["headers"]["X-Project-ID"],
        client_id=craft.get("auth", {}).get("CLIENT_ID", "em-runtime-mcp"),
        access_token=settings.craft_access_token,
    )
