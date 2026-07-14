"""Data source adapters — CRAFT MCP primary, DuckDB offline fallback."""

from __future__ import annotations

import os
from typing import Protocol

from config.settings import get_settings
from models.verification import CraftConnection, QueryResult, TermDefinition
from tools.adapters.craft_mcp_adapter import CraftMCPAdapter
from tools.adapters.duckdb_adapter import DuckDBAdapter


class DataSourceAdapter(Protocol):
    def list_connections(self) -> list[CraftConnection]: ...
    def get_schema(self, table_fqn: str) -> dict: ...
    def resolve_term(self, term: str) -> TermDefinition: ...
    def execute(self, sql: str, connection: str = "") -> QueryResult: ...
    def sample(self, table_fqn: str, limit: int = 10) -> QueryResult: ...
    def is_online(self) -> bool: ...


def get_adapter() -> DataSourceAdapter:
    offline = os.getenv("TRUSTSQL_OFFLINE_MODE", "false").lower() in ("1", "true", "yes")
    craft = CraftMCPAdapter()
    if offline or not craft.is_online():
        return DuckDBAdapter()
    return craft
