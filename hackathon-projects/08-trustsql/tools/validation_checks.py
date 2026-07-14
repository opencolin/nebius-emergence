"""Validation check templates for SQL verification."""

from __future__ import annotations

from models.verification import (
    BusinessIntent,
    ParsedSQL,
    ValidationQuery,
    VerificationHypothesis,
    VerificationRequest,
)
from utils.coerce import as_str


def generate_hypotheses(
    intent: BusinessIntent,
    parsed: ParsedSQL,
    alignment_gaps: list[str],
) -> list[VerificationHypothesis]:
    hypotheses: list[VerificationHypothesis] = []
    idx = 0

    if len(parsed.joins) > 0 or len(parsed.tables) > 1:
        idx += 1
        hypotheses.append(
            VerificationHypothesis(
                id=f"h{idx}",
                description="Join may cause row duplication inflating aggregated metrics",
                check_type="join_cardinality",
                severity="high",
            )
        )

    if intent.time_range and not _has_time_filter(parsed):
        idx += 1
        hypotheses.append(
            VerificationHypothesis(
                id=f"h{idx}",
                description=f"Missing time filter for '{intent.time_range}'",
                check_type="missing_filters",
                severity="high",
            )
        )

    if intent.required_filters or intent.resolved_terms:
        idx += 1
        hypotheses.append(
            VerificationHypothesis(
                id=f"h{idx}",
                description="Business filters may be missing from WHERE clause",
                check_type="missing_filters",
                severity="high",
            )
        )

    if parsed.aggregations:
        for agg in parsed.aggregations:
            if "COUNT(" in agg.upper() and "DISTINCT" not in agg.upper():
                idx += 1
                hypotheses.append(
                    VerificationHypothesis(
                        id=f"h{idx}",
                        description="COUNT(*) may overcount — consider COUNT(DISTINCT ...)",
                        check_type="aggregation",
                        severity="medium",
                    )
                )
                break

    if intent.aggregation and as_str(intent.aggregation).lower() in ("avg", "average"):
        if not any("AVG" in a.upper() for a in parsed.aggregations):
            idx += 1
            hypotheses.append(
                VerificationHypothesis(
                    id=f"h{idx}",
                    description="Business question asks for average but SQL may not use AVG",
                    check_type="aggregation",
                    severity="high",
                )
            )

    if intent.entity_grain and not parsed.group_by:
        idx += 1
        hypotheses.append(
            VerificationHypothesis(
                id=f"h{idx}",
                description=f"Expected granularity '{intent.entity_grain}' but no GROUP BY found",
                check_type="granularity",
                severity="medium",
            )
        )

    for gap in alignment_gaps[:3]:
        idx += 1
        hypotheses.append(
            VerificationHypothesis(
                id=f"h{idx}",
                description=gap,
                check_type="business_intent",
                severity="medium",
            )
        )

    return hypotheses[:8]


def generate_validation_queries(
    request: VerificationRequest,
    intent: BusinessIntent,
    parsed: ParsedSQL,
    hypotheses: list[VerificationHypothesis],
    schema_prefix: str,
    offline: bool = False,
) -> list[ValidationQuery]:
    queries: list[ValidationQuery] = []
    prefix = "" if offline else (schema_prefix or "")

    def tbl(name: str) -> str:
        if offline:
            return name.lower()
        if prefix and not name.upper().startswith(prefix.upper().split(".")[0]):
            return f"{prefix}.{name}"
        return name

    for h in hypotheses:
        if h.check_type == "join_cardinality":
            sql = _join_cardinality_sql(parsed, tbl, request.sql)
            if sql:
                queries.append(ValidationQuery(h.id, sql, h.check_type, h.description))

        elif h.check_type == "missing_filters":
            sql = _filter_coverage_sql(intent, parsed, tbl, offline=offline)
            if sql:
                queries.append(ValidationQuery(h.id, sql, h.check_type, h.description))

        elif h.check_type == "aggregation":
            sql = _aggregation_check_sql(parsed, tbl)
            if sql:
                queries.append(ValidationQuery(h.id, sql, h.check_type, h.description))

        elif h.check_type == "granularity":
            sql = _granularity_sql(intent, tbl)
            if sql:
                queries.append(ValidationQuery(h.id, sql, h.check_type, h.description))

    # Always run baseline comparison
    safe_sql = request.sql.strip().rstrip(";")
    queries.insert(
        0,
        ValidationQuery("baseline", f"SELECT COUNT(*) AS row_count FROM ({safe_sql}) sub", "baseline", "Baseline row count"),
    )
    return queries[:8]


def _has_time_filter(parsed: ParsedSQL) -> bool:
    combined = " ".join(parsed.where_clauses).upper()
    return any(k in combined for k in ("2024", "2025", "DATE_TRUNC", "YEAR", "BETWEEN", ">="))


def _join_cardinality_sql(parsed: ParsedSQL, tbl, original_sql: str) -> str | None:
    tables = parsed.tables
    if len(tables) < 2:
        return None
    t0 = tables[0].split(".")[-1]
    t1 = tables[1].split(".")[-1]
    return f"""
SELECT
  (SELECT COUNT(*) FROM {tbl(t0)}) AS left_count,
  (SELECT COUNT(*) FROM {tbl(t1)}) AS right_count,
  (SELECT COUNT(*) FROM ({original_sql.strip().rstrip(';')})) AS result_count
""".strip()


def _filter_coverage_sql(intent: BusinessIntent, parsed: ParsedSQL, tbl, offline: bool = False) -> str | None:
    for term_def in intent.resolved_terms.values():
        if term_def.sql_pattern and "status" in as_str(term_def.sql_pattern).lower():
            return f"""
SELECT
  COUNT(*) AS total_users,
  SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) AS active_users,
  ROUND(100.0 * SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS active_pct
FROM {tbl('USERS')}
""".strip()
    if intent.time_range and "2025" in intent.time_range:
        year_filter = "EXTRACT(YEAR FROM created_at) = 2025" if not offline else "YEAR(created_at) = 2025"
        return f"""
SELECT
  COUNT(*) AS orders_2025,
  (SELECT COUNT(*) FROM {tbl('ORDERS')}) AS orders_all,
  ROUND(100.0 * COUNT(*) / NULLIF((SELECT COUNT(*) FROM {tbl('ORDERS')}), 0), 2) AS pct_2025
FROM {tbl('ORDERS')}
WHERE {year_filter}
""".strip()
    return None


def _aggregation_check_sql(parsed: ParsedSQL, tbl) -> str | None:
    return f"""
SELECT
  COUNT(*) AS count_all,
  COUNT(DISTINCT order_id) AS count_distinct_orders
FROM {tbl('ORDER_ITEMS')}
""".strip()


def _granularity_sql(intent: BusinessIntent, tbl) -> str | None:
    if "month" in as_str(intent.entity_grain).lower() or "monthly" in as_str(intent.time_range).lower():
        return f"""
SELECT COUNT(DISTINCT DATE_TRUNC('month', created_at)) AS distinct_months
FROM {tbl('ORDERS')}
WHERE EXTRACT(YEAR FROM created_at) = 2025
""".strip()
    return None
