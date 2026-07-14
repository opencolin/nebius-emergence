"""Runtime configuration for the IDC / PanCancer data science agent."""
import os
from dataclasses import dataclass
from pathlib import Path


MCP_URL = os.environ.get("CRAFT_MCP_URL", "https://nebius.emergence.ai/mcp")
PROJECT_ID = os.environ.get("CRAFT_PROJECT_ID", "1f7e14d8-ca66-46cf-bfef-fc288bc24c0e")

OAUTH_CLIENT_ID = "em-runtime-mcp"
OAUTH_METADATA_URL = os.environ.get(
    "CRAFT_OAUTH_METADATA_URL",
    "https://runtime.prod.emergence.ai/keycloak/realms/hub/.well-known/openid-configuration",
)
OAUTH_CALLBACK_PORT = int(os.environ.get("CRAFT_OAUTH_CALLBACK_PORT", "9876"))
OAUTH_SCOPES = "openid profile email organization"
TOKEN_CACHE_PATH = Path(__file__).parent / ".token_cache.json"

def _project_suffix() -> str:
    return os.environ.get("CRAFT_PROJECT_ID", PROJECT_ID).split("-")[0]


DEFAULT_CONNECTION_SLUG = os.environ.get("CRAFT_CONNECTION_SLUG", "")
DEFAULT_IDC_CONNECTION_SLUG = os.environ.get(
    "IDC_CONNECTION_SLUG", DEFAULT_CONNECTION_SLUG or f"idc-{_project_suffix()}"
)
DEFAULT_PANCANCER_CONNECTION_SLUG = os.environ.get(
    "PANCANCER_CONNECTION_SLUG",
    DEFAULT_CONNECTION_SLUG or f"pancancer-atlas-1-{_project_suffix()}",
)


@dataclass(frozen=True)
class DatasetTarget:
    alias: str
    connection: str
    database: str
    schema: str
    schema_fqn: str
    table_schema: str = ""

    @property
    def schema_arg(self) -> dict:
        return {"schema_name": self.schema, "schema_fqn": self.schema_fqn}

    def table_fqn(self, table_name: str) -> str:
        schema = self.table_schema or self.schema
        return f"{self.database}.{schema}.{table_name}"


def headers() -> dict[str, str]:
    return {"X-Project-ID": os.environ.get("CRAFT_PROJECT_ID", PROJECT_ID)}


def make_target(
    *,
    alias: str,
    connection: str | None = None,
    database: str,
    schema: str | None = None,
    schema_fqn: str | None = None,
    table_schema: str | None = None,
) -> DatasetTarget:
    resolved_connection = (connection or os.environ.get("CRAFT_CONNECTION_SLUG") or "").strip()
    resolved_database = database.strip()
    resolved_schema = (schema or resolved_database).strip()
    resolved_alias = alias.strip().upper()
    resolved_schema_fqn = (schema_fqn or "").strip()
    if not resolved_schema_fqn and resolved_connection:
        resolved_schema_fqn = f"{resolved_connection}.{resolved_database}"
    return DatasetTarget(
        alias=resolved_alias,
        connection=resolved_connection,
        database=resolved_database,
        schema=resolved_schema,
        schema_fqn=resolved_schema_fqn,
        table_schema=(table_schema or "").strip(),
    )


def default_targets(connection: str | None = None) -> dict[str, DatasetTarget]:
    """Build the default biomedical targets.

    The connection slugs are project-specific, so defaults are derived from the project id
    and can still be overridden by env or the app's advanced settings. Text2SQL is scoped at
    the database level; child table schemas are discovered separately when the UI checks access.
    """
    resolved_idc_connection = connection or DEFAULT_IDC_CONNECTION_SLUG
    resolved_pancancer_connection = connection or DEFAULT_PANCANCER_CONNECTION_SLUG
    return {
        "IDC": make_target(
            alias="IDC",
            connection=resolved_idc_connection,
            database=os.environ.get("IDC_DATABASE", "IDC"),
            schema=os.environ.get("IDC_SCHEMA", os.environ.get("IDC_DATABASE", "IDC")),
            schema_fqn=os.environ.get("IDC_SCHEMA_FQN"),
            table_schema=os.environ.get("IDC_TABLE_SCHEMA", ""),
        ),
        "PANCANCER_ATLAS_1": make_target(
            alias="PANCANCER_ATLAS_1",
            connection=resolved_pancancer_connection,
            database=os.environ.get("PANCANCER_DATABASE", "PANCANCER_ATLAS_1"),
            schema=os.environ.get("PANCANCER_SCHEMA", os.environ.get("PANCANCER_DATABASE", "PANCANCER_ATLAS_1")),
            schema_fqn=os.environ.get("PANCANCER_SCHEMA_FQN"),
            table_schema=os.environ.get("PANCANCER_TABLE_SCHEMA", ""),
        ),
    }


def validate_targets(targets: dict[str, DatasetTarget]) -> None:
    missing = []
    for target in targets.values():
        if not target.connection:
            missing.append(f"{target.alias}: connection slug")
        if not target.schema_fqn:
            missing.append(f"{target.alias}: schema_fqn")
    if missing:
        raise ValueError("Missing CRAFT dataset settings: " + ", ".join(missing))
