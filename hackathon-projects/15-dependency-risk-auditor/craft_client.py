"""Authenticated Craft MCP session + the LOCKED query path.

The whole point of this module: the model never gets to run its own SQL. The only way to
touch data is `ask()`, which runs the fixed generate_sql -> execute_query -> get_result_page
triplet — the model supplies a natural-language `question` and a `connection`, nothing else.
`execute_query` is never exposed as a model tool, so hand-written SQL is structurally
impossible, not merely discouraged.

Schema-discovery helpers (search_schema / get_schema / sample_data) are read-only metadata /
fixed previews — not arbitrary SQL — so they're safe to expose.
"""
import contextlib
import json
import time
from dataclasses import dataclass, field

from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamablehttp_client

import config
from craft_auth import build_oauth_provider


@dataclass
class QueryResult:
    question: str | None = None
    sql: str | None = None
    connection: str | None = None
    columns: list[str] = field(default_factory=list)
    rows: list[list] = field(default_factory=list)
    # Per-phase wall-clock (seconds) so we can see whether generate_sql (Craft's Text2SQL
    # LLM), execute_query (Snowflake), or get_result_page (payload transfer) dominates.
    timings: dict = field(default_factory=dict)

    @property
    def dicts(self) -> list[dict]:
        return [dict(zip(self.columns, r)) for r in self.rows]


class MCPResponseError(Exception):
    """The MCP server returned an unexpected/error shape (transient upstream outage, or an
    {"ok": false, "error": ...} payload). Raised with a clear message so callers — and the
    LLM reading the tool result — can tell 'retry the server' apart from 'my request was
    wrong'. This IS retried by the caller's backoff wrapper."""


class ResponseTooLargeError(Exception):
    """The result page exceeded the server's 24000-char cap and was truncated to an
    unusable envelope. Deterministic (retrying won't help) — deliberately NOT a subclass of
    MCPResponseError so the retry wrapper ignores it and the message reaches the model
    immediately, telling it to select smaller/fewer columns."""


def _expect(resp: dict, *path, tool: str):
    if isinstance(resp, dict) and resp.get("ok") is False:
        raise MCPResponseError(f"{tool}: server returned an error: {resp.get('error', resp)}")
    node = resp
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise MCPResponseError(
                f"{tool}: malformed response (missing '{key}'). "
                f"This is usually a transient server issue — retry. Raw: {resp!r:.400}"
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
    # When the payload is large, Craft wraps the real result as a JSON STRING under "data"
    # with a top-level "truncated" flag. If truncated, that string is cut mid-JSON and is
    # unusable — surface an actionable, non-retried error. If not truncated, parse it back.
    if isinstance(body, dict) and "preview" not in body and isinstance(body.get("data"), str):
        if body.get("truncated"):
            raise ResponseTooLargeError(
                "The result exceeded the server's 24000-char limit and was truncated. Select "
                "fewer/smaller columns and retry. For deps_dev, use "
                'ARRAY_SIZE("Advisories") AS "advisory_count" instead of the raw "Advisories" '
                'blob. For github_repos, fetch ONE manifest\'s "content" per query (filter by '
                '"sample_repo_name" and "sample_path"), not many at once.'
            )
        try:
            inner = json.loads(body["data"])
            body = inner.get("result", inner)
        except Exception as e:
            raise MCPResponseError(f"get_result_page: could not parse wrapped 'data' payload: {e}")
    preview = _expect(body, "preview", tool="get_result_page")
    return _expect(preview, "columns", tool="get_result_page"), _expect(preview, "rows", tool="get_result_page")


def parse_plotly(resp: dict) -> dict:
    inner = _expect(resp, "generate_plotly_chart", "plotly_json", "plotly_json", tool="generate_plotly_chart")
    return {"data": inner.get("data", []), "layout": inner.get("layout", {})}


def _conn(name: str) -> dict:
    conn = config.CONNECTIONS.get(name)
    if conn is None:
        raise ValueError(
            f"unknown connection '{name}'; expected one of {list(config.CONNECTIONS)}"
        )
    return conn


class CraftClient:
    def __init__(self):
        self._stack: contextlib.AsyncExitStack | None = None
        self._session: ClientSession | None = None

    async def __aenter__(self) -> "CraftClient":
        auth = await build_oauth_provider()
        self._stack = contextlib.AsyncExitStack()
        try:
            read, write, _ = await self._stack.enter_async_context(
                streamablehttp_client(config.MCP_URL, auth=auth, headers=config.HEADERS)
            )
            self._session = await self._stack.enter_async_context(ClientSession(read, write))
            await self._session.initialize()
        except BaseException:
            await self._stack.aclose()
            self._stack = self._session = None
            raise
        return self

    async def __aexit__(self, *exc):
        if self._stack is not None:
            await self._stack.aclose()
            self._stack = self._session = None

    async def _call(self, tool: str, args: dict) -> dict:
        result = await self._session.call_tool(tool, args)
        return json.loads(result.content[0].text)

    # --- schema discovery (read-only metadata; no arbitrary SQL) ---
    async def search_schema(self, connection: str, query: str) -> dict:
        conn = _conn(connection)
        resp = await self._call(
            "search_schema", {"connection": conn["slug"], "query": query, "limit": 15}
        )
        results = resp.get("list_metadata", {}).get("results", [])
        return {
            "results": [
                {
                    "name": r.get("name"),
                    "type": r.get("type"),
                    "fqn": r.get("fully_qualified_name"),
                    "description": (r.get("description") or "")[:200],
                }
                for r in results
            ]
        }

    async def get_schema(self, connection: str, fqn: str) -> dict:
        conn = _conn(connection)
        resp = await self._call(
            "get_schema", {"connection": conn["slug"], "fqn": fqn, "include_children": True}
        )
        meta = resp.get("metadata", {})
        cols = [
            {
                "name": c.get("name"),
                "data_type": c.get("data_type"),
                "description": (c.get("description") or "")[:160],
            }
            for c in (meta.get("children") or [])
            if c.get("type") == "column"
        ]
        children = [
            {"name": c.get("name"), "type": c.get("type"), "fqn": c.get("fully_qualified_name")}
            for c in (meta.get("children") or [])
            if c.get("type") in ("table", "database_schema")
        ]
        out = {"name": meta.get("name"), "fqn": meta.get("fully_qualified_name")}
        if cols:
            out["columns"] = cols
        if children:
            out["children"] = children
        return out

    async def sample_data(self, connection: str, table_fqn: str, limit: int = 5) -> dict:
        conn = _conn(connection)
        resp = await self._call(
            "sample_data",
            {"connection": conn["slug"], "table_fqn": table_fqn, "limit": limit},
        )
        sample = resp.get("sample", resp)
        return {"columns": sample.get("columns"), "rows": sample.get("rows")}

    # --- the LOCKED query path: generate_sql -> execute_query -> get_result_page ---
    async def ask(self, connection: str, question: str, *, max_rows: int = 1000) -> QueryResult:
        conn = _conn(connection)
        t0 = time.perf_counter()
        gen = await self._call(
            "generate_sql",
            {
                "connection": conn["slug"],
                "question": question,
                "schema": {"schema_name": conn["schema_name"], "schema_fqn": conn["schema_fqn"]},
            },
        )
        t1 = time.perf_counter()
        sql = parse_generate_sql(gen)
        exe = await self._call(
            "execute_query", {"connection": conn["slug"], "sql": sql, "max_rows": max_rows}
        )
        t2 = time.perf_counter()
        artifact = parse_execute_query(exe)
        page = await self._call(
            "get_result_page", {"artifact_fqn": artifact, "offset": 0, "limit": max_rows}
        )
        t3 = time.perf_counter()
        columns, rows = parse_result_page(page)
        timings = {
            "generate_sql_s": round(t1 - t0, 2),
            "execute_query_s": round(t2 - t1, 2),
            "get_result_page_s": round(t3 - t2, 2),
            "craft_total_s": round(t3 - t0, 2),
        }
        return QueryResult(
            question=question, sql=sql, connection=connection,
            columns=columns, rows=rows, timings=timings,
        )

    async def run_sql(self, connection: str, sql: str, *, max_rows: int = 1000) -> QueryResult:
        """FAST path: run a caller-provided read-only SELECT directly via execute_query ->
        get_result_page, skipping generate_sql entirely (which was ~107s/call). The SQL is
        written by the model from the pre-seeded schema; execute_query only accepts SELECTs."""
        conn = _conn(connection)
        t0 = time.perf_counter()
        exe = await self._call(
            "execute_query", {"connection": conn["slug"], "sql": sql, "max_rows": max_rows}
        )
        t1 = time.perf_counter()
        artifact = parse_execute_query(exe)
        page = await self._call(
            "get_result_page", {"artifact_fqn": artifact, "offset": 0, "limit": max_rows}
        )
        t2 = time.perf_counter()
        columns, rows = parse_result_page(page)
        timings = {
            "generate_sql_s": 0.0,
            "execute_query_s": round(t1 - t0, 2),
            "get_result_page_s": round(t2 - t1, 2),
            "craft_total_s": round(t2 - t0, 2),
        }
        return QueryResult(
            question=None, sql=sql, connection=connection,
            columns=columns, rows=rows, timings=timings,
        )

    async def chart(self, chart_type: str, data: list[dict], options: dict) -> dict:
        resp = await self._call(
            "generate_plotly_chart",
            {"chart_type": chart_type, "data": data, "options": options or {}},
        )
        return parse_plotly(resp)
