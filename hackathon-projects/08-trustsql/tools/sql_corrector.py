"""Rule-based and template-based SQL correction."""

from __future__ import annotations

import re

from models.verification import BusinessIntent, CheckResult, VerificationRequest
from utils.coerce import as_str


def build_corrected_sql(
    request: VerificationRequest,
    intent: BusinessIntent | None,
    alignment_gaps: list[str],
    check_results: list[CheckResult],
) -> tuple[str, str, str]:
    """
    Build corrected SQL using templates first, then incremental rules.
    Returns (sql, explanation, source) where source is 'template' | 'rules'.
    """
    template = _match_template(request, intent)
    if template:
        return template[0], template[1], "template"

    sql, explanation = _apply_incremental_rules(
        request, intent, alignment_gaps, check_results
    )
    return sql, explanation, "rules"


def _schema_prefix(request: VerificationRequest) -> str:
    return request.schema_fqn or "THELOOK_ECOMMERCE.THELOOK_ECOMMERCE"


def _match_template(
    request: VerificationRequest,
    intent: BusinessIntent | None,
) -> tuple[str, str] | None:
    """High-confidence correction templates for known business question patterns."""
    from tools.thelook_schema import (
        thelook_active_customers_sql,
        thelook_aov_sql,
        thelook_monthly_revenue_sql,
    )

    q = request.business_question.lower()
    schema = _schema_prefix(request)
    craft_mode = request.data_source_mode.value == "craft"

    if (
        ("monthly" in q or "month" in q)
        and ("revenue" in q or "average" in q or "avg" in q)
        and ("2025" in q or (intent and "2025" in (intent.time_range or "")))
    ):
        sql = thelook_monthly_revenue_sql(schema) if craft_mode else _offline_monthly_revenue()
        return (
            sql,
            "Template: SUM revenue per month, then AVG across months; "
            "filter completed orders in 2025 (CRAFT Snowflake schema).",
        )

    if "active customer" in q or ("active" in q and "customer" in q):
        sql = thelook_active_customers_sql(schema) if craft_mode else _offline_active_customers()
        return sql, "Template: users with completed orders in 2025 (USERS has no status column on CRAFT)."

    if ("order value" in q or "aov" in q) and ("average" in q or "avg" in q):
        sql = thelook_aov_sql(schema) if craft_mode else _offline_aov()
        return sql, "Template: total revenue / distinct orders for Q1 2025."

    return None


def _offline_monthly_revenue() -> str:
    return """SELECT AVG(monthly_revenue) AS avg_monthly_revenue
FROM (
    SELECT DATE_TRUNC('month', o.created_at) AS month, SUM(oi.sale_price) AS monthly_revenue
    FROM orders o JOIN order_items oi ON o.id = oi.order_id JOIN users u ON o.user_id = u.id
    WHERE u.status = 'Active' AND YEAR(o.created_at) = 2025
    GROUP BY 1
) monthly_totals"""


def _offline_active_customers() -> str:
    return """SELECT COUNT(DISTINCT u.id) AS active_customers
FROM users u JOIN orders o ON u.id = o.user_id
WHERE u.status = 'Active' AND YEAR(o.created_at) = 2025"""


def _offline_aov() -> str:
    return """SELECT SUM(oi.sale_price) / NULLIF(COUNT(DISTINCT o.id), 0) AS avg_order_value
FROM orders o JOIN order_items oi ON o.id = oi.order_id
WHERE o.status = 'Complete' AND o.created_at >= '2025-01-01' AND o.created_at < '2025-04-01'"""


def _apply_incremental_rules(
    request: VerificationRequest,
    intent: BusinessIntent | None,
    alignment_gaps: list[str],
    check_results: list[CheckResult],
) -> tuple[str, str]:
    sql = request.sql.strip().rstrip(";")
    changes: list[str] = []
    sql_lower = sql.lower()
    added_conditions: set[str] = set()

    def add_condition(condition: str, change_msg: str) -> None:
        nonlocal sql, sql_lower
        key = condition.lower().strip()
        if key in added_conditions:
            return
        if key.replace(" ", "") in sql_lower.replace(" ", ""):
            return
        sql = _inject_where(sql, condition)
        sql_lower = sql.lower()
        added_conditions.add(key)
        changes.append(change_msg)

    recommendations = [c.recommendation for c in check_results if c.recommendation]

    if _needs_active_filter(request, intent, alignment_gaps):
        col = "u.status = 'Active'" if re.search(r"\bu\.", sql, re.IGNORECASE) else "status = 'Active'"
        add_condition(col, f"Added active customer filter ({col})")

    if intent and "2025" in (intent.time_range or "") and "2025" not in sql_lower:
        add_condition("EXTRACT(YEAR FROM o.created_at) = 2025", "Added 2025 year filter on orders")

    if "avg(oi.sale_price)" in sql_lower:
        sql = re.sub(
            r"AVG\s*\(\s*oi\.sale_price\s*\)",
            "SUM(oi.sale_price) / NULLIF(COUNT(DISTINCT o.id), 0)",
            sql,
            flags=re.IGNORECASE,
        )
        changes.append("Changed AVG(line_item_price) to SUM(revenue)/COUNT(DISTINCT orders)")

    for check in check_results:
        if check.check_type == "aggregation" and check.status.value == "fail":
            if "count(*)" in sql_lower and "count(distinct" not in sql_lower:
                sql = re.sub(r"COUNT\s*\(\s*\*\s*\)", "COUNT(DISTINCT o.id)", sql, flags=re.IGNORECASE)
                changes.append("Changed COUNT(*) to COUNT(DISTINCT o.id)")
                break

    if intent:
        for term in intent.resolved_terms.values():
            if not term.sql_pattern or not term.definition:
                continue
            if "status" in as_str(term.sql_pattern).lower() and "active" in term.term.lower():
                col = "u.status = 'Active'" if re.search(r"\bu\.", sql, re.IGNORECASE) else "status = 'Active'"
                add_condition(col, f"Added {term.term} filter per CRAFT term definition")

    if not changes and not recommendations:
        return sql, "No automatic corrections applied."

    explanation = "Applied fixes: " + "; ".join(changes) if changes else ""
    if recommendations:
        explanation += (" " if explanation else "") + "Recommendations: " + "; ".join(recommendations[:3])
    return sql, explanation or "Applied check recommendations."


def remaining_issues(
    request: VerificationRequest,
    intent: BusinessIntent | None,
    corrected_sql: str,
) -> list[str]:
    """Return alignment gaps that still exist in corrected SQL."""
    from tools.business_rules import evaluate_business_rules, term_violated

    gaps: list[str] = []
    sql_lower = corrected_sql.lower()
    q = request.business_question.lower()

    if "2025" in q and "2025" not in sql_lower and "year" not in sql_lower:
        gaps.append("Missing 2025 date filter")
    if "active" in q and "active" not in sql_lower and "status" not in sql_lower:
        gaps.append("Missing active customer filter")
    if "monthly" in q and "date_trunc" not in sql_lower:
        gaps.append("Missing monthly grouping")

    if intent:
        for term in intent.resolved_terms.values():
            if term_violated(term, corrected_sql):
                gaps.append(f"Term '{term.term}' pattern still missing: {term.sql_pattern}")

    if intent and intent.resolved_terms:
        br_status, _, _, _ = evaluate_business_rules(intent.resolved_terms, corrected_sql)
        if br_status.value == "fail":
            gaps.append("Business rules still violated")

    return gaps


def _needs_active_filter(
    request: VerificationRequest,
    intent: BusinessIntent | None,
    alignment_gaps: list[str],
) -> bool:
    q = request.business_question.lower()
    if "active" in q:
        return True
    if any("active" in as_str(g).lower() for g in alignment_gaps):
        return True
    if intent and any("active" in as_str(f).lower() for f in intent.required_filters):
        return True
    return False


def _inject_where(sql: str, condition: str) -> str:
    if re.search(r"\bWHERE\b", sql, re.IGNORECASE):
        return re.sub(
            r"(\bWHERE\b\s+)(.+?)(\s+(?:GROUP\s+BY|ORDER\s+BY|HAVING|LIMIT)\b)",
            lambda m: f"{m.group(1)}{m.group(2).rstrip()} AND {condition}{m.group(3)}",
            sql,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )
    match = re.search(r"\s+(GROUP\s+BY|ORDER\s+BY|HAVING|LIMIT)\b", sql, re.IGNORECASE)
    if match:
        idx = match.start()
        return sql[:idx].rstrip() + f"\nWHERE {condition}" + sql[idx:]
    return sql + f"\nWHERE {condition}"
