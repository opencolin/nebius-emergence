"""Authenticated CRAFT MCP session wrapper and response parsers."""
import contextlib
import json

from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from . import config
from .craft_auth import build_oauth_provider


class MCPResponseError(Exception):
    """Raised when CRAFT returns an explicit error or an unexpected payload shape."""


def _expect(resp: dict, *path, tool: str):
    if isinstance(resp, dict) and resp.get("ok") is False:
        raise MCPResponseError(f"{tool}: server returned an error: {resp.get('error', resp)}")
    node = resp
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise MCPResponseError(
                f"{tool}: malformed response (missing '{key}'). Raw: {resp!r:.400}"
            )
        node = node[key]
    return node


def parse_generate_sql(resp: dict) -> str:
    return _expect(resp, "generate_sql", "sql", tool="generate_sql")


def parse_execute_query(resp: dict) -> str:
    body = resp.get("result", resp)
    return _expect(body, "execute_query", "artifact_fqn", tool="execute_query")


def parse_result_page(resp: dict) -> tuple[list[str], list[list[str]]]:
    body = resp.get("result", resp)
    preview = _expect(body, "preview", tool="get_result_page")
    columns = _expect(preview, "columns", tool="get_result_page")
    rows = _expect(preview, "rows", tool="get_result_page")
    return columns, rows


def parse_plotly(resp: dict) -> dict:
    inner = _expect(resp, "generate_plotly_chart", "plotly_json", "plotly_json", tool="generate_plotly_chart")
    return {"data": inner.get("data", []), "layout": inner.get("layout", {})}


class CraftClient:
    def __init__(self):
        self._stack: contextlib.AsyncExitStack | None = None
        self._session: ClientSession | None = None

    async def __aenter__(self) -> "CraftClient":
        auth = await build_oauth_provider()
        self._stack = contextlib.AsyncExitStack()
        try:
            read, write, _ = await self._stack.enter_async_context(
                streamablehttp_client(config.MCP_URL, auth=auth, headers=config.headers())
            )
            self._session = await self._stack.enter_async_context(ClientSession(read, write))
            await self._session.initialize()
        except BaseException:
            await self._stack.aclose()
            self._stack = None
            self._session = None
            raise
        return self

    async def __aexit__(self, *_exc):
        if self._stack is not None:
            await self._stack.aclose()
            self._stack = None
            self._session = None

    async def _call(self, tool: str, args: dict) -> dict:
        if self._session is None:
            raise RuntimeError("CraftClient session is not initialized.")
        result = await self._session.call_tool(tool, args)
        structured = getattr(result, "structuredContent", None)
        if structured is not None:
            return structured
        if not result.content:
            return {}
        text = getattr(result.content[0], "text", "")
        return json.loads(text) if text else {}
