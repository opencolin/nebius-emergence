"""Evaluate validation query results into check results."""

from __future__ import annotations

from models.verification import CheckResult, CheckStatus, QueryResult, ValidationQuery


def evaluate_result(vq: ValidationQuery, result: QueryResult) -> CheckResult:
    if result.error:
        return CheckResult(
            hypothesis_id=vq.hypothesis_id,
            check_type=vq.check_type,
            status=CheckStatus.SKIP,
            validation_sql=vq.sql,
            query_result=result,
            reasoning=f"Query failed: {result.error}",
        )

    rows = result.to_dict_rows()
    status = CheckStatus.PASS
    reasoning = "No issues detected"
    recommendation = ""
    metric = None

    if vq.check_type == "baseline":
        status = CheckStatus.PASS
        reasoning = f"Original query returns {rows[0].get('row_count', '?')} rows"

    elif vq.check_type == "join_cardinality" and rows:
        r = rows[0]
        result_count = float(r.get("result_count") or r.get("RESULT_COUNT") or 0)
        left = float(r.get("left_count") or r.get("LEFT_COUNT") or 1)
        ratio = result_count / max(left, 1)
        metric = ratio
        if ratio > 1.5:
            status = CheckStatus.FAIL
            reasoning = f"Result row count ({result_count:.0f}) is {ratio:.1f}x the primary table — likely join duplication"
            recommendation = "Use DISTINCT on grain key or aggregate before joining"
        elif ratio > 1.1:
            status = CheckStatus.WARN
            reasoning = f"Mild row inflation detected (ratio {ratio:.2f})"
            recommendation = "Verify join keys and cardinality"

    elif vq.check_type == "missing_filters" and rows:
        r = rows[0]
        if "active_pct" in r or "ACTIVE_PCT" in r:
            pct = float(r.get("active_pct") or r.get("ACTIVE_PCT") or 100)
            if pct < 100:
                status = CheckStatus.FAIL
                reasoning = f"Only {pct:.0f}% of users are active — missing status filter would overcount"
                recommendation = "Add WHERE users.status = 'Active'"
        if "pct_2025" in r or "PCT_2025" in r:
            pct = float(r.get("pct_2025") or r.get("PCT_2025") or 100)
            if pct < 100:
                status = CheckStatus.FAIL
                reasoning = f"Only {pct:.0f}% of orders are in 2025 — missing year filter skews results"
                recommendation = "Add WHERE EXTRACT(YEAR FROM created_at) = 2025"

    elif vq.check_type == "aggregation" and rows:
        r = rows[0]
        c_all = float(r.get("count_all") or r.get("COUNT_ALL") or 0)
        c_dist = float(r.get("count_distinct_orders") or r.get("COUNT_DISTINCT_ORDERS") or 0)
        if c_all > c_dist:
            status = CheckStatus.FAIL
            reasoning = f"COUNT(*)={c_all:.0f} vs COUNT(DISTINCT order_id)={c_dist:.0f} — overcounting risk"
            recommendation = "Use COUNT(DISTINCT order_id) for order-level metrics"
            metric = c_all / max(c_dist, 1)

    elif vq.check_type == "granularity" and rows:
        r = rows[0]
        months = float(r.get("distinct_months") or r.get("DISTINCT_MONTHS") or 0)
        if months > 0 and months < 12:
            status = CheckStatus.WARN
            reasoning = f"Only {months:.0f} distinct months in 2025 data — verify date range"
            recommendation = "Confirm GROUP BY DATE_TRUNC('month', ...) is present in original SQL"

    elif vq.check_type == "business_intent":
        status = CheckStatus.WARN
        reasoning = vq.description

    return CheckResult(
        hypothesis_id=vq.hypothesis_id,
        check_type=vq.check_type,
        status=status,
        validation_sql=vq.sql,
        query_result=result,
        metric_value=metric,
        reasoning=reasoning,
        recommendation=recommendation,
    )
