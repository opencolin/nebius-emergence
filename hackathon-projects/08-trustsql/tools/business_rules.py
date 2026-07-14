"""Business rule evaluation against resolved CRAFT terms."""

from __future__ import annotations

from models.verification import CheckStatus, TermDefinition
from utils.coerce import as_str


def format_term_evidence(term: TermDefinition) -> str:
    """Human-readable evidence line for a resolved business term."""
    parts = [f"**{term.term.title()}**: {term.definition}"]
    if term.sql_pattern:
        parts.append(f"Expected pattern: `{term.sql_pattern}`")
    if term.related_columns:
        parts.append(f"Columns: {', '.join(term.related_columns)}")
    return " — ".join(parts)


def term_violated(term: TermDefinition, sql: str) -> bool:
    """Return True if SQL appears to violate the term's expected pattern."""
    if not term.sql_pattern:
        return False
    sql_lower = sql.lower()
    pattern = as_str(term.sql_pattern).lower()

    # Status filter: users.status = 'Active'
    if "status" in pattern and "=" in pattern:
        if "active" in term.term.lower():
            return "active" not in sql_lower and "status" not in sql_lower
        return pattern.split("=")[0].strip() not in sql_lower

    # Revenue aggregation
    if "sum(" in pattern and "revenue" in term.term.lower():
        return "sum(" not in sql_lower and "sale_price" not in sql_lower

    # Monthly grain
    if "date_trunc" in pattern and "month" in term.term.lower():
        return "date_trunc" not in sql_lower and "month" not in sql_lower

    # Generic: key fragment from pattern should appear in SQL
    key = pattern.split("(")[0].strip()
    return bool(key) and key not in sql_lower


def evaluate_business_rules(
    resolved_terms: dict[str, TermDefinition],
    sql: str,
) -> tuple[CheckStatus, str, list[str], str]:
    """
    Evaluate SQL against resolved business terms.
    Returns (status, reasoning, evidence_lines, recommendation).
    """
    if not resolved_terms:
        return CheckStatus.PASS, "No business terms to validate.", [], ""

    violations: list[str] = []
    evidence: list[str] = []
    recommendations: list[str] = []

    for term in resolved_terms.values():
        if not term.definition or term.definition.startswith("No offline definition"):
            continue
        evidence.append(format_term_evidence(term))
        if term_violated(term, sql):
            violations.append(term.term)
            if term.sql_pattern:
                recommendations.append(f"Add filter/pattern for '{term.term}': `{term.sql_pattern}`")

    if violations:
        status = CheckStatus.FAIL if len(violations) >= 2 else CheckStatus.WARN
        reasoning = (
            f"SQL may violate {len(violations)} business rule(s): "
            + ", ".join(f"'{v}'" for v in violations)
            + ". The query does not appear to include the governed term definitions."
        )
        recommendation = " ".join(recommendations) if recommendations else (
            "Align SQL filters and aggregations with CRAFT term definitions."
        )
        return status, reasoning, evidence, recommendation

    return (
        CheckStatus.PASS,
        "SQL aligns with all resolved CRAFT business term definitions.",
        evidence,
        "",
    )
