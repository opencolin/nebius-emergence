"""Dataset-aware tools exposed to the biomedical data science LLM."""
import asyncio
import json
import os
from dataclasses import asdict

from .config import DatasetTarget
from .craft_client import (
    MCPResponseError,
    parse_execute_query,
    parse_generate_sql,
    parse_plotly,
    parse_result_page,
)


async def _with_retry(fn, *, attempts: int = 7, base_delay: float = 1.0, max_delay: float = 20.0):
    last = None
    for i in range(attempts):
        try:
            return await fn()
        except MCPResponseError as e:
            last = e
            if i < attempts - 1:
                await asyncio.sleep(min(base_delay * (2 ** i), max_delay))
    raise last


TOOL_DEFINITIONS = [
    {
        "name": "note",
        "description": (
            "Record your current reasoning for the user to see live: the hypothesis, "
            "schema clue, caveat, or next step. Call this before important data actions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"thought": {"type": "string"}},
            "required": ["thought"],
        },
    },
    {
        "name": "list_configured_datasets",
        "description": "Return the configured IDC and PANCANCER_ATLAS_1 dataset targets.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "search_schema",
        "description": (
            "Find tables/columns by keyword. Optionally pass dataset='IDC' or "
            "dataset='PANCANCER_ATLAS_1' to prefer matches in that dataset."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keyword(s), e.g. modality, mutation, survival."},
                "dataset": {"type": "string", "description": "Optional dataset alias."},
                "limit": {"type": "integer", "description": "Max hits, default 20."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_schema",
        "description": (
            "Read a table's columns, types, and descriptions. Use an exact fully-qualified "
            "name from search_schema."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "fqn": {"type": "string", "description": "Fully-qualified table name from search results."},
                "dataset": {"type": "string", "description": "Optional dataset alias for connection selection."},
            },
            "required": ["fqn"],
        },
    },
    {
        "name": "sample_data",
        "description": (
            "Peek at a few rows to understand values and formats. If table_fqn is just a "
            "table name, dataset is required so the app can build DATABASE.SCHEMA.TABLE."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset": {"type": "string", "description": "IDC or PANCANCER_ATLAS_1."},
                "table_fqn": {"type": "string", "description": "Table name or DATABASE.SCHEMA.TABLE."},
                "limit": {"type": "integer", "description": "Rows to sample, default 5."},
            },
            "required": ["dataset", "table_fqn"],
        },
    },
    {
        "name": "generate_sql",
        "description": (
            "Translate a plain-English analytical question into SQL for one configured "
            "dataset. Do not write SQL yourself; pass the question and dataset."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset": {"type": "string", "description": "IDC or PANCANCER_ATLAS_1."},
                "question": {"type": "string", "description": "Analytical question in plain English."},
            },
            "required": ["dataset", "question"],
        },
    },
    {
        "name": "execute_query",
        "description": "Execute SQL returned by generate_sql. Returns an artifact_fqn handle.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset": {"type": "string", "description": "Dataset whose connection should execute the SQL."},
                "sql": {"type": "string", "description": "SQL returned by generate_sql."},
                "max_rows": {"type": "integer", "description": "Maximum rows, default 500."},
            },
            "required": ["dataset", "sql"],
        },
    },
    {
        "name": "get_result_page",
        "description": "Read rows from a previously executed query artifact.",
        "input_schema": {
            "type": "object",
            "properties": {
                "artifact_fqn": {"type": "string"},
                "offset": {"type": "integer", "description": "Row offset, default 0."},
                "limit": {"type": "integer", "description": "Rows to return, default 500."},
            },
            "required": ["artifact_fqn"],
        },
    },
    {
        "name": "generate_plotly_chart",
        "description": "Build a chart from collected rows and save it as a PNG.",
        "input_schema": {
            "type": "object",
            "properties": {
                "chart_type": {"type": "string", "description": "bar, line, scatter, heatmap, etc."},
                "data": {"type": "array", "items": {"type": "object"}},
                "options": {"type": "object", "description": "title, x_label, y_label, color, etc."},
            },
            "required": ["chart_type", "data"],
        },
    },
]


class ToolExecutor:
    def __init__(self, client, out_dir: str, targets: dict[str, DatasetTarget]):
        self._client = client
        self._out_dir = out_dir
        self._targets = {alias.upper(): target for alias, target in targets.items()}
        self.sql_log: list[tuple[str, str, str]] = []  # (dataset, question, sql)
        self.chart_paths: list[str] = []
        self.collected: list[dict] = []
        self.notes: list[str] = []
        self._last_question: str | None = None
        self._last_dataset: str | None = None
        self._chart_index = 0

    async def run(self, name: str, tool_input: dict) -> str:
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None:
            return f"ERROR: unknown tool '{name}'"
        try:
            return await handler(tool_input)
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"

    async def _tool_note(self, args: dict) -> str:
        self.notes.append(args["thought"])
        return "noted"

    async def _tool_list_configured_datasets(self, _args: dict) -> str:
        return json.dumps({alias: asdict(target) for alias, target in self._targets.items()})

    async def _tool_search_schema(self, args: dict) -> str:
        target = self._target(args.get("dataset"), required=False)
        connection = target.connection if target else self._default_connection()
        resp = await self._client._call(
            "search_schema",
            {"connection": connection, "query": args["query"], "limit": args.get("limit", 20)},
        )
        items = _compact_search_items(resp)
        if target:
            items = _prefer_target_items(items, target)
        return json.dumps(items[: args.get("limit", 20)])

    async def _tool_get_schema(self, args: dict) -> str:
        target = self._target(args.get("dataset"), required=False)
        connection = target.connection if target else self._default_connection()
        resp = await self._client._call(
            "get_schema",
            {"connection": connection, "fqn": args["fqn"], "include_children": True},
        )
        return _compact_schema(resp)

    async def _tool_sample_data(self, args: dict) -> str:
        target = self._target(args.get("dataset"))
        table_fqn = _normalize_table_fqn(args["table_fqn"], target)
        resp = await self._client._call(
            "sample_data",
            {"connection": target.connection, "table_fqn": table_fqn, "limit": args.get("limit", 5)},
        )
        sample = resp.get("sample", resp)
        return json.dumps({"table_fqn": table_fqn, "columns": sample.get("columns"), "rows": sample.get("rows")})

    async def _tool_generate_sql(self, args: dict) -> str:
        target = self._target(args.get("dataset"))
        question = args["question"]
        self._last_question = question
        self._last_dataset = target.alias

        async def call():
            resp = await self._client._call(
                "generate_sql",
                {"connection": target.connection, "question": question, "schema": target.schema_arg},
            )
            return parse_generate_sql(resp)

        sql = await _with_retry(call, attempts=3, base_delay=2.0)
        self.sql_log.append((target.alias, question, sql))
        return sql

    async def _tool_execute_query(self, args: dict) -> str:
        target = self._target(args.get("dataset") or self._last_dataset)

        async def call():
            resp = await self._client._call(
                "execute_query",
                {"connection": target.connection, "sql": args["sql"], "max_rows": args.get("max_rows", 500)},
            )
            return parse_execute_query(resp)

        return await _with_retry(call)

    async def _tool_get_result_page(self, args: dict) -> str:
        async def call():
            resp = await self._client._call(
                "get_result_page",
                {
                    "artifact_fqn": args["artifact_fqn"],
                    "offset": args.get("offset", 0),
                    "limit": args.get("limit", 500),
                },
            )
            return parse_result_page(resp)

        columns, rows = await _with_retry(call)
        self.collected.append(
            {
                "dataset": self._last_dataset,
                "question": self._last_question,
                "columns": columns,
                "rows": rows,
            }
        )
        return json.dumps({"columns": columns, "rows": rows})

    async def _tool_generate_plotly_chart(self, args: dict) -> str:
        from .charts import render_chart

        resp = await self._client._call(
            "generate_plotly_chart",
            {"chart_type": args["chart_type"], "data": args["data"], "options": args.get("options", {})},
        )
        figure = parse_plotly(resp)
        self._chart_index += 1
        path = os.path.join(self._out_dir, f"chart_{self._chart_index}.png")
        render_chart(figure, path)
        self.chart_paths.append(path)
        return f"Chart saved to {os.path.basename(path)}"

    def _target(self, alias: str | None, *, required: bool = True) -> DatasetTarget | None:
        if alias:
            key = alias.strip().upper()
            if key in self._targets:
                return self._targets[key]
            raise ValueError(f"Unknown dataset {alias!r}; configured datasets are {list(self._targets)}")
        if required:
            if len(self._targets) == 1:
                return next(iter(self._targets.values()))
            raise ValueError("dataset is required; use IDC or PANCANCER_ATLAS_1")
        return None

    def _default_connection(self) -> str:
        connections = {target.connection for target in self._targets.values()}
        if len(connections) == 1:
            return next(iter(connections))
        raise ValueError("dataset is required because configured targets use multiple connections")


def _normalize_table_fqn(table_fqn: str, target: DatasetTarget) -> str:
    parts = [p.strip('"') for p in table_fqn.strip().split(".") if p]
    if len(parts) == 1:
        return target.table_fqn(parts[0])
    if len(parts) == 2:
        return f"{target.database}.{parts[0]}.{parts[1]}"
    if len(parts) == 4 and parts[0] == target.connection:
        return ".".join(parts[1:])
    return ".".join(parts)


def _compact_search_items(resp: dict) -> list[dict]:
    results = resp.get("list_metadata", {}).get("results", [])
    items = []
    for row in results:
        items.append(
            {
                "name": row.get("name"),
                "type": row.get("type"),
                "fqn": row.get("fully_qualified_name"),
                "description": (row.get("description") or "")[:240],
            }
        )
    return items


def _prefer_target_items(items: list[dict], target: DatasetTarget) -> list[dict]:
    def score(item: dict) -> int:
        fqn = str(item.get("fqn") or "").upper()
        return (
            int(target.database.upper() in fqn)
            + int(target.schema.upper() in fqn)
            + int(bool(target.table_schema) and target.table_schema.upper() in fqn)
        )

    return sorted(items, key=score, reverse=True)


def _compact_schema(resp: dict) -> str:
    meta = resp.get("metadata", {})
    children = meta.get("children") or []
    columns = []
    tables = []
    for child in children:
        child_type = child.get("type")
        if child_type == "column":
            columns.append(
                {
                    "name": child.get("name"),
                    "data_type": child.get("data_type"),
                    "description": (child.get("description") or "")[:180],
                }
            )
        elif child_type == "table":
            tables.append(
                {
                    "name": child.get("name"),
                    "fqn": child.get("fully_qualified_name"),
                    "description": (child.get("description") or "")[:180],
                }
            )
    return json.dumps(
        {
            "name": meta.get("name"),
            "type": meta.get("type"),
            "fqn": meta.get("fully_qualified_name"),
            "description": (meta.get("description") or "")[:300],
            "tables": tables[:80],
            "columns": columns[:200],
        }
    )
