"""DuckDB offline fallback adapter with sample e-commerce schema."""

from __future__ import annotations

import duckdb

from config.settings import ROOT
from models.verification import CraftConnection, GeneratedSQLMeta, QueryResult, TermDefinition

SCHEMA = "THELOOK_ECOMMERCE.THELOOK_ECOMMERCE"

TERM_DEFINITIONS = {
    "active customer": TermDefinition(
        term="active customer",
        definition="A user with status = 'Active' in the USERS table",
        sql_pattern="users.status = 'Active'",
        related_columns=["USERS.status"],
    ),
    "revenue": TermDefinition(
        term="revenue",
        definition="Sum of sale_price from ORDER_ITEMS for completed orders",
        sql_pattern="SUM(order_items.sale_price)",
        related_columns=["ORDER_ITEMS.sale_price"],
    ),
    "monthly": TermDefinition(
        term="monthly",
        definition="Aggregated by calendar month using DATE_TRUNC",
        sql_pattern="DATE_TRUNC('month', ...)",
    ),
}


class DuckDBAdapter:
    def __init__(self) -> None:
        self._conn = duckdb.connect(":memory:")
        self._seed()
        self.tool_calls: list[str] = []

    def is_online(self) -> bool:
        return True

    def list_connections(self) -> list[CraftConnection]:
        return [
            CraftConnection(
                slug="offline-thelook",
                display_name="TheLook E-Commerce (Offline)",
                database_fqn="THELOOK_ECOMMERCE",
                schema_fqn=SCHEMA,
                key_tables=["ORDERS", "ORDER_ITEMS", "USERS", "PRODUCTS"],
            )
        ]

    def _seed(self) -> None:
        self._conn.execute("""
            CREATE TABLE users AS SELECT * FROM (VALUES
                (1, 'Active', '2024-01-15'::TIMESTAMP),
                (2, 'Active', '2024-06-01'::TIMESTAMP),
                (3, 'Cancelled', '2024-03-10'::TIMESTAMP),
                (4, 'Active', '2025-01-05'::TIMESTAMP),
                (5, 'Inactive', '2023-11-20'::TIMESTAMP)
            ) t(id, status, created_at)
        """)
        self._conn.execute("""
            CREATE TABLE orders AS SELECT * FROM (VALUES
                (101, 1, 'Complete', '2025-01-10'::TIMESTAMP),
                (102, 1, 'Complete', '2025-02-15'::TIMESTAMP),
                (103, 2, 'Cancelled', '2025-01-20'::TIMESTAMP),
                (104, 3, 'Complete', '2025-03-01'::TIMESTAMP),
                (105, 4, 'Complete', '2025-01-25'::TIMESTAMP),
                (106, 4, 'Complete', '2025-02-28'::TIMESTAMP)
            ) t(id, user_id, status, created_at)
        """)
        self._conn.execute("""
            CREATE TABLE order_items AS SELECT * FROM (VALUES
                (101, 101, 1, 50.0),
                (102, 101, 2, 30.0),
                (103, 102, 1, 100.0),
                (104, 103, 3, 75.0),
                (105, 104, 1, 40.0),
                (106, 105, 2, 60.0),
                (107, 105, 3, 25.0),
                (108, 106, 1, 90.0)
            ) t(id, order_id, product_id, sale_price)
        """)
        self._conn.execute("""
            CREATE TABLE products AS SELECT * FROM (VALUES
                (1, 'Shirt'), (2, 'Pants'), (3, 'Hat')
            ) t(id, name)
        """)

    def get_schema(self, table_fqn: str) -> dict:
        table = table_fqn.split(".")[-1].lower()
        try:
            cols = self._conn.execute(f"DESCRIBE {table}").fetchall()
            return {"table": table, "columns": [{"name": c[0], "type": c[1]} for c in cols]}
        except Exception as e:
            return {"error": str(e)}

    def resolve_term(self, term: str) -> TermDefinition:
        self.tool_calls.append(f"resolve_term:{term}")
        key = term.lower().strip()
        for k, v in TERM_DEFINITIONS.items():
            if k in key or key in k:
                return v
        return TermDefinition(term=term, definition=f"No offline definition for '{term}'")

    def execute(self, sql: str, connection: str = "") -> QueryResult:
        self.tool_calls.append("execute_query")
        # Rewrite Snowflake qualified names for offline tables
        sql = sql.replace("THELOOK_ECOMMERCE.THELOOK_ECOMMERCE.", "")
        sql = sql.replace("DATE_TRUNC('month',", "DATE_TRUNC('month',")
        try:
            result = self._conn.execute(sql).fetchall()
            cols = [d[0] for d in self._conn.description] if self._conn.description else []
            return QueryResult(columns=cols, rows=[list(r) for r in result], row_count=len(result))
        except Exception as e:
            return QueryResult(error=str(e))

    def sample(self, table_fqn: str, limit: int = 10) -> QueryResult:
        table = table_fqn.split(".")[-1].lower()
        return self.execute(f"SELECT * FROM {table} LIMIT {limit}")

    def generate_sql(
        self,
        question: str,
        connection: str = "",
        schema_fqn: str = "",
    ) -> GeneratedSQLMeta:
        self.tool_calls.append("generate_sql")
        q = question.lower()
        if "active customer" in q or "customers" in q:
            sql = (
                "SELECT COUNT(DISTINCT u.id) AS active_customers\n"
                "FROM users u\n"
                "JOIN orders o ON u.id = o.user_id\n"
                "WHERE o.status = 'Complete'"
            )
        elif "revenue" in q or "monthly" in q:
            sql = (
                "SELECT DATE_TRUNC('month', o.created_at) AS month,\n"
                "       SUM(oi.sale_price) AS monthly_revenue\n"
                "FROM orders o\n"
                "JOIN order_items oi ON o.order_id = oi.order_id\n"
                "WHERE o.status = 'Complete'\n"
                "GROUP BY 1"
            )
        else:
            sql = "SELECT COUNT(*) AS row_count FROM orders WHERE status = 'Complete'"
        return GeneratedSQLMeta(
            sql=sql,
            explanation="Offline demo SQL (CRAFT generate_sql unavailable).",
            assumptions=["Uses local DuckDB sample schema", "Maps to simplified table names"],
        )
