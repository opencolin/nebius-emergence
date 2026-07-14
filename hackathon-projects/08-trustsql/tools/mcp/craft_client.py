"""CRAFT MCP client — JSON-RPC tools/call over Streamable HTTP."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

from config.settings import get_settings
from tools.mcp.config import load_craft_mcp_config

try:
    import streamlit as st

    from tools.mcp.craft_oauth import get_access_token_from_session as _oauth_token
except ImportError:
    st = None  # type: ignore[assignment]
    _oauth_token = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


class CraftMCPError(Exception):
    pass


def _extract_tool_content(result: Any) -> Any:
    if isinstance(result, dict):
        if "content" in result:
            parts = result["content"]
            if isinstance(parts, list) and parts:
                texts = []
                for part in parts:
                    if isinstance(part, dict) and part.get("type") == "text":
                        text = part.get("text", "")
                        try:
                            return json.loads(text)
                        except json.JSONDecodeError:
                            texts.append(text)
                if len(texts) == 1:
                    return texts[0]
                return "\n".join(texts)
        if "structuredContent" in result:
            return result["structuredContent"]
    return result


class CraftMCPClient:
    """Invokes CRAFT via MCP tools/call. Same endpoint as Cursor mcp.json."""

    def __init__(self, access_token: str | None = None) -> None:
        self._cfg = load_craft_mcp_config()
        if access_token:
            self._cfg.access_token = access_token
        elif _oauth_token and st is not None:
            try:
                oauth = _oauth_token(st.session_state)
                if oauth:
                    self._cfg.access_token = oauth
            except Exception:
                pass
        if not self._cfg.access_token:
            session_token = os.getenv("CRAFT_ACCESS_TOKEN_SESSION") or os.getenv("CRAFT_ACCESS_TOKEN")
            if session_token:
                self._cfg.access_token = session_token
        self._session_id: str | None = None
        self._request_id = 0

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "X-Project-ID": self._cfg.project_id,
        }
        if self._cfg.access_token:
            headers["Authorization"] = f"Bearer {self._cfg.access_token}"
        if self._session_id:
            headers["MCP-Session-Id"] = self._session_id
        return headers

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    def _parse_response(self, response: httpx.Response) -> dict[str, Any]:
        if "mcp-session-id" in response.headers:
            self._session_id = response.headers["mcp-session-id"]
        text = response.text.strip()
        if not text:
            return {}
        if text.startswith("event:") or "\ndata:" in text:
            for line in text.split("\n"):
                if line.startswith("data:"):
                    return json.loads(line[5:].strip())
        try:
            return response.json()
        except json.JSONDecodeError:
            for line in text.split("\n"):
                line = line.strip()
                if line.startswith("{"):
                    return json.loads(line)
            raise CraftMCPError(f"Unparseable MCP response: {text[:500]}")

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(self._cfg.url, headers=self._headers(), json=payload)
            if response.status_code == 401:
                raise CraftMCPError(
                    "CRAFT MCP auth failed (401). Use sidebar **Sign in with CRAFT**, "
                    "set CRAFT_ACCESS_TOKEN in .env, or enable offline mode."
                )
            response.raise_for_status()
            data = self._parse_response(response)
            if "error" in data:
                raise CraftMCPError(str(data["error"]))
            return data.get("result", data)

    def initialize(self) -> None:
        result = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "trustsql", "version": "1.0.0"},
                },
            }
        )
        logger.debug("MCP initialized: %s", result)
        self._post(
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            }
        )

    def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if not self._session_id:
            self.initialize()
        result = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }
        )
        return _extract_tool_content(result)

    def is_available(self) -> bool:
        if get_settings().offline_mode:
            return False
        return bool(self._cfg.access_token)

    def test_connection(self) -> tuple[bool, str]:
        try:
            self.call_tool("list_data_connections", {})
            return True, "Connected to CRAFT MCP"
        except CraftMCPError as e:
            return False, str(e)
