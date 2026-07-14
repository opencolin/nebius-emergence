"""CRAFT MCP tool helpers with real response parsing."""

from __future__ import annotations

from typing import Any

from models.verification import GeneratedSQLMeta, QueryResult, TermDefinition
from utils.coerce import as_str
from tools.mcp.craft_client import CraftMCPClient


def _unwrap(raw: Any) -> Any:
    """Unwrap MCP tool response envelopes."""
    if isinstance(raw, dict):
        if "ok" in raw:
            if not raw.get("ok"):
                err = raw.get("error", {})
                return {"error": err.get("message", str(err))}
            for key in (
                "execute_query",
                "generate_sql",
                "sample",
                "resolve_term",
                "connections",
                "metadata",
                "preview",
                "results",
            ):
                if key in raw:
                    return raw[key]
        return raw
    return raw


def _to_query_result(raw: Any, client: CraftMCPClient | None = None) -> QueryResult:
    raw = _unwrap(raw)
    if isinstance(raw, str):
        return QueryResult(error=raw)
    if not isinstance(raw, dict):
        return QueryResult(error=f"Unexpected result type: {type(raw)}")
    if "error" in raw:
        return QueryResult(error=str(raw["error"]))

    # execute_query may return artifact only — fetch rows via get_result_page
    if "artifact_fqn" in raw and "rows" not in raw and "columns" not in raw and client:
        page = _unwrap(client.call_tool("get_result_page", {"artifact_fqn": raw["artifact_fqn"], "limit": 500}))
        if isinstance(page, dict) and "preview" in page:
            page = page["preview"]
        if isinstance(page, dict):
            raw = {**raw, **page}

    columns = raw.get("columns", [])
    rows = raw.get("rows", [])
    if rows and isinstance(rows[0], dict):
        rows = [[r.get(c) for c in columns] for r in rows]
    return QueryResult(
        columns=columns,
        rows=rows,
        row_count=raw.get("row_count", raw.get("total_rows", len(rows))),
        truncated=bool(raw.get("truncated", False)),
    )


def list_data_connections(client: CraftMCPClient) -> list[dict[str, Any]]:
    raw = _unwrap(client.call_tool("list_data_connections", {}))
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        return raw.get("connections", raw.get("data", [raw]))
    return []


def get_schema(client: CraftMCPClient, connection: str, fqn: str) -> dict[str, Any]:
    # FQN must include connection slug prefix per CRAFT API
    if fqn.count(".") == 2:
        fqn = f"{connection}.{fqn}"
    raw = _unwrap(client.call_tool("get_schema", {"connection": connection, "fqn": fqn}))
    return raw if isinstance(raw, dict) else {"raw": raw}


def resolve_term(client: CraftMCPClient, term: str) -> TermDefinition:
    raw = _unwrap(client.call_tool("resolve_term", {"term": term}))
    if isinstance(raw, dict):
        definition = as_str(raw.get("definition") or "")
        if not definition and raw.get("memories"):
            definition = as_str(raw["memories"])
        sql_pattern = as_str(raw.get("sql_pattern") or "")
        return TermDefinition(
            term=term,
            definition=definition or f"No CRAFT definition for '{term}'",
            sql_pattern=sql_pattern,
            related_columns=raw.get("related_columns", []) or [],
            raw=raw,
        )
    return TermDefinition(term=term, definition=str(raw))


def sample_data(
    client: CraftMCPClient, connection: str, table_fqn: str, limit: int = 10
) -> QueryResult:
    # sample_data expects database.schema.table (3 parts)
    parts = table_fqn.split(".")
    if len(parts) == 4:
        table_fqn = ".".join(parts[1:])
    raw = client.call_tool(
        "sample_data",
        {"connection": connection, "table_fqn": table_fqn, "limit": limit},
    )
    return _to_query_result(raw, client)


def execute_query(
    client: CraftMCPClient, sql: str, connection: str, max_rows: int = 500
) -> QueryResult:
    raw = client.call_tool(
        "execute_query",
        {"sql": sql, "connection": connection, "max_rows": max_rows},
    )
    return _to_query_result(raw, client)


def search_schema(client: CraftMCPClient, query: str) -> list[dict[str, Any]]:
    raw = _unwrap(client.call_tool("search_schema", {"query": query}))
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        return raw.get("results", raw.get("matches", []))
    return []


def _schema_payload(connection: str, schema_fqn: str) -> dict[str, str]:
    parts = [p for p in schema_fqn.split(".") if p]
    schema_name = parts[-1] if parts else "THELOOK_ECOMMERCE"
    full_fqn = schema_fqn if schema_fqn.startswith(connection) else f"{connection}.{schema_fqn}"
    return {"schema_name": schema_name, "schema_fqn": full_fqn}


def generate_sql(
    client: CraftMCPClient,
    question: str,
    connection: str,
    schema_fqn: str,
) -> GeneratedSQLMeta:
    raw = client.call_tool(
        "generate_sql",
        {
            "question": question,
            "connection": connection,
            "schema": _schema_payload(connection, schema_fqn),
        },
    )
    data = _unwrap(raw)
    if isinstance(data, dict) and "error" in data:
        raise RuntimeError(str(data["error"]))
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected generate_sql response: {data!r}")

    sql = data.get("sql") or data.get("query") or ""
    if not sql:
        raise RuntimeError("CRAFT generate_sql returned no SQL")

    assumptions = data.get("assumptions") or []
    if isinstance(assumptions, str):
        assumptions = [assumptions]
    return GeneratedSQLMeta(
        sql=sql.strip(),
        explanation=(data.get("explanation") or "").strip(),
        assumptions=[str(a) for a in assumptions if a],
    )
