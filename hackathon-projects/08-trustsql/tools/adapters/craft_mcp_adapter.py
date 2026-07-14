"""CRAFT MCP data adapter."""

from __future__ import annotations

import logging

from config.settings import get_settings
from models.verification import CraftConnection, GeneratedSQLMeta, QueryResult, TermDefinition
from tools.mcp.craft_client import CraftMCPClient, CraftMCPError
from tools.mcp import craft_tools

logger = logging.getLogger(__name__)


class CraftMCPAdapter:
    def __init__(self) -> None:
        self._client: CraftMCPClient | None = None
        self._settings = get_settings()
        self.tool_calls: list[str] = []

    def _get_client(self) -> CraftMCPClient:
        if self._client is None:
            self._client = CraftMCPClient()
        return self._client

    def _log_tool(self, name: str) -> None:
        self.tool_calls.append(name)

    def is_online(self) -> bool:
        try:
            client = self._get_client()
            return client.is_available()
        except Exception:
            return False

    def list_connections(self) -> list[CraftConnection]:
        connections_cfg = self._settings.craft_connections.get("connections", {})
        result = []
        for slug, cfg in connections_cfg.items():
            result.append(
                CraftConnection(
                    slug=slug,
                    display_name=cfg.get("display_name", slug),
                    database_fqn=cfg.get("database_fqn", ""),
                    schema_fqn=cfg.get("schema_fqn", ""),
                    key_tables=cfg.get("key_tables", []),
                )
            )
        try:
            self._log_tool("list_data_connections")
            raw = craft_tools.list_data_connections(self._get_client())
            if raw:
                for item in raw:
                    slug = item.get("slug", item.get("name", ""))
                    if slug and not any(c.slug == slug for c in result):
                        result.append(
                            CraftConnection(
                                slug=slug,
                                display_name=item.get("name", item.get("description", slug)),
                                database_fqn=item.get("description", ""),
                                schema_fqn=f"{item.get('description', 'THELOOK_ECOMMERCE')}.THELOOK_ECOMMERCE",
                            )
                        )
        except CraftMCPError as e:
            logger.warning("list_data_connections failed: %s", e)
        return result

    def get_schema(self, table_fqn: str) -> dict:
        self._log_tool("get_schema")
        conn = self._default_connection()
        return craft_tools.get_schema(self._get_client(), conn.slug, table_fqn)

    def resolve_term(self, term: str) -> TermDefinition:
        self._log_tool(f"resolve_term:{term}")
        return craft_tools.resolve_term(self._get_client(), term)

    def execute(self, sql: str, connection: str = "") -> QueryResult:
        self._log_tool("execute_query")
        conn = connection or self._default_connection().slug
        return craft_tools.execute_query(self._get_client(), sql, conn)

    def sample(self, table_fqn: str, limit: int = 10) -> QueryResult:
        self._log_tool("sample_data")
        conn = self._default_connection()
        return craft_tools.sample_data(self._get_client(), conn.slug, table_fqn, limit)

    def generate_sql(
        self,
        question: str,
        connection: str = "",
        schema_fqn: str = "",
    ) -> GeneratedSQLMeta:
        self._log_tool("generate_sql")
        conn_slug = connection or self._default_connection().slug
        schema = schema_fqn or self._default_connection().schema_fqn
        return craft_tools.generate_sql(self._get_client(), question, conn_slug, schema)

    def _default_connection(self) -> CraftConnection:
        connections = self.list_connections()
        default_slug = self._settings.craft_connections.get(
            "default_connection", "thelook-ecommerce-YOUR_PROJECT_SUFFIX"
        )
        for c in connections:
            if c.slug == default_slug:
                return c
        return connections[0] if connections else CraftConnection(
            slug=default_slug, display_name="TheLook", database_fqn="THELOOK_ECOMMERCE",
            schema_fqn="THELOOK_ECOMMERCE.THELOOK_ECOMMERCE"
        )
