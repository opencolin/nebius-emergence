"""THELOOK E-Commerce schema helpers for CRAFT / Snowflake."""

from __future__ import annotations

SCHEMA = "THELOOK_ECOMMERCE.THELOOK_ECOMMERCE"

# Real CRAFT/Snowflake column names (lowercase, must be quoted in SQL)
ORDERS_PK = "order_id"
ORDER_ITEMS_FK = "order_id"
USERS_PK = "id"
ORDER_STATUS_COMPLETE = "Complete"
CREATED_AT_EPOCH = 'TO_TIMESTAMP("{alias}"."created_at" / 1000000)'


def q(col: str) -> str:
    """Quote lowercase Snowflake identifier."""
    return f'"{col}"'


def table(name: str, schema: str = SCHEMA) -> str:
    return f"{schema}.{name}"


def thelook_monthly_revenue_sql(schema: str = SCHEMA) -> str:
    """Correct SQL for average monthly revenue from completed orders in 2025."""
    o, oi, u = "o", "oi", "u"
    ts = CREATED_AT_EPOCH.format(alias=o)
    return f"""SELECT AVG(monthly_revenue) AS avg_monthly_revenue
FROM (
    SELECT DATE_TRUNC('month', {ts}) AS month,
           SUM({oi}.{q("sale_price")}) AS monthly_revenue
    FROM {table("ORDERS", schema)} {o}
    JOIN {table("ORDER_ITEMS", schema)} {oi} ON {o}.{q(ORDERS_PK)} = {oi}.{q(ORDER_ITEMS_FK)}
    JOIN {table("USERS", schema)} {u} ON {o}.{q("user_id")} = {u}.{q(USERS_PK)}
    WHERE {o}.{q("status")} = '{ORDER_STATUS_COMPLETE}'
      AND {ts} >= '2025-01-01'
      AND {ts} < '2026-01-01'
    GROUP BY 1
) monthly_totals"""


def thelook_active_customers_sql(schema: str = SCHEMA) -> str:
    """Active customers = users with completed orders in 2025 (no status on USERS)."""
    o, u = "o", "u"
    ts = CREATED_AT_EPOCH.format(alias=o)
    return f"""SELECT COUNT(DISTINCT {u}.{q(USERS_PK)}) AS active_customers
FROM {table("USERS", schema)} {u}
JOIN {table("ORDERS", schema)} {o} ON {u}.{q(USERS_PK)} = {o}.{q("user_id")}
WHERE {o}.{q("status")} = '{ORDER_STATUS_COMPLETE}'
  AND {ts} >= '2025-01-01'
  AND {ts} < '2026-01-01'"""


def thelook_aov_sql(schema: str = SCHEMA) -> str:
    o, oi = "o", "oi"
    ts = CREATED_AT_EPOCH.format(alias=o)
    return f"""SELECT SUM({oi}.{q("sale_price")}) / NULLIF(COUNT(DISTINCT {o}.{q(ORDERS_PK)}), 0) AS avg_order_value
FROM {table("ORDERS", schema)} {o}
JOIN {table("ORDER_ITEMS", schema)} {oi} ON {o}.{q(ORDERS_PK)} = {oi}.{q(ORDER_ITEMS_FK)}
WHERE {o}.{q("status")} = '{ORDER_STATUS_COMPLETE}'
  AND {ts} >= '2025-01-01'
  AND {ts} < '2025-04-01'"""
