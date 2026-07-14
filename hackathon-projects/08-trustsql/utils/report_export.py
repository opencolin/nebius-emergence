"""Report export utilities."""

from __future__ import annotations

import json
from datetime import datetime

from models.verification import VerificationReport


def export_json(report: VerificationReport) -> str:
    data = {
        "generated_at": datetime.utcnow().isoformat(),
        "business_question": report.business_question,
        "original_sql": report.original_sql,
        "confidence_score": report.confidence_score,
        "confidence_label": report.confidence_label,
        "corrected_sql": report.corrected_sql,
        "summary": report.summary,
        "sql_source": report.sql_source,
        "generated_sql_explanation": report.generated_sql_explanation,
        "cards": [
            {
                "dimension": c.dimension,
                "label": c.label,
                "status": c.status.value,
                "score": c.score,
                "reasoning": c.reasoning,
                "evidence": c.evidence,
                "validation_sql": c.validation_sql,
                "recommendation": c.recommendation,
            }
            for c in report.cards
        ],
        "mcp_tool_calls": report.mcp_tool_calls,
        "phase_log": report.phase_log,
    }
    return json.dumps(data, indent=2)


def export_markdown(report: VerificationReport) -> str:
    lines = [
        "# TrustSQL Verification Report",
        "",
        f"**Confidence:** {report.confidence_score:.0f}% ({report.confidence_label})",
        "",
        "## Business Question",
        report.business_question,
        "",
        "## Original SQL",
        "```sql",
        report.original_sql,
        "```",
        "",
        "## Summary",
        report.summary,
        "",
    ]
    if report.sql_source == "generated":
        lines.extend([
            f"**SQL source:** CRAFT `generate_sql`",
            report.generated_sql_explanation,
            "",
        ])
    lines.extend([
        "## Verification Cards",
    ])
    for card in report.cards:
        icon = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}.get(card.status.value, "?")
        lines.extend([
            f"### {card.label} [{icon}] — {card.score:.0f}%",
            card.reasoning,
            "",
        ])
        if card.evidence:
            lines.append("**Evidence:**")
            for e in card.evidence:
                lines.append(f"- {e}")
            lines.append("")
        if card.validation_sql:
            lines.extend(["**Validation SQL:**", "```sql", card.validation_sql, "```", ""])
        if card.recommendation:
            lines.extend([f"**Recommendation:** {card.recommendation}", ""])

    lines.extend([
        "## Suggested Corrected SQL",
        "```sql",
        report.corrected_sql,
        "```",
        "",
        "## MCP Tool Audit Trail",
    ])
    for call in report.mcp_tool_calls:
        lines.append(f"- `{call}`")
    return "\n".join(lines)
