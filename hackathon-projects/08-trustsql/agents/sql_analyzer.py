"""Phase 2: Parse and analyze SQL structure."""

from __future__ import annotations

from models.verification import ParsedSQL, VerificationState
from tools.adapters import get_adapter
from tools.sql_parser import parse_sql


class SQLAnalyzer:
    name = "SQLAnalyzer"

    def __init__(self) -> None:
        self.adapter = get_adapter()

    def run(self, state: VerificationState) -> VerificationState:
        dialect = "snowflake" if state.request.data_source_mode.value == "craft" else ""
        parsed = parse_sql(state.request.sql, dialect=dialect or "snowflake")
        state.parsed_sql = parsed

        for table in parsed.tables[:3]:
            try:
                self.adapter.get_schema(table)
            except Exception:
                pass

        state.phase_log.append(
            f"SQL parsed: tables={parsed.tables}, joins={len(parsed.joins)}, aggs={parsed.aggregations}"
        )
        if hasattr(self.adapter, "tool_calls"):
            state.mcp_tool_calls.extend(self.adapter.tool_calls)
        return state
