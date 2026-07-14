"""Phase 3: Compare SQL against business intent."""

from __future__ import annotations

from models.verification import VerificationState
from prompts.templates import ALIGNMENT_SYSTEM
from utils.coerce import as_str, as_str_list
from utils.llm_client import LLMClient


class AlignmentChecker:
    name = "AlignmentChecker"

    def __init__(self) -> None:
        self.llm = LLMClient()

    def run(self, state: VerificationState) -> VerificationState:
        intent = state.intent
        parsed = state.parsed_sql
        gaps: list[str] = []

        if intent and parsed:
            if intent.time_range and "2025" in intent.time_range:
                where_text = " ".join(parsed.where_clauses).lower()
                if "2025" not in where_text and "year" not in where_text:
                    gaps.append("Business question specifies 2025 but SQL has no year filter")

            if intent.aggregation and as_str(intent.aggregation).lower() in ("average", "avg"):
                if not any("avg" in a.lower() for a in parsed.aggregations):
                    gaps.append("Question asks for average but SQL does not use AVG()")

            if "active" in state.request.business_question.lower():
                where_text = " ".join(parsed.where_clauses).lower()
                sql_lower = state.request.sql.lower()
                craft = state.request.data_source_mode.value == "craft"
                if craft:
                    if "complete" not in where_text and "status" not in where_text:
                        gaps.append(
                            "Question mentions active customers but SQL has no order status = 'Complete' filter"
                        )
                elif "active" not in where_text and "status" not in where_text:
                    gaps.append("Question mentions active customers but SQL has no status filter")

            if "monthly" in state.request.business_question.lower():
                group_text = " ".join(parsed.group_by).lower()
                if "month" not in group_text and "date_trunc" not in group_text:
                    gaps.append("Question asks for monthly granularity but SQL has no month grouping")

            for term_def in intent.resolved_terms.values():
                if term_def.sql_pattern:
                    pattern_lower = as_str(term_def.sql_pattern).lower()
                    sql_lower = state.request.sql.lower()
                    key_part = pattern_lower.split("=")[0].strip() if "=" in pattern_lower else pattern_lower
                    if key_part and key_part not in sql_lower:
                        gaps.append(f"CRAFT term '{term_def.term}' expects: {term_def.sql_pattern}")

        llm_data = self.llm.complete_json(
            ALIGNMENT_SYSTEM,
            f"Question: {state.request.business_question}\nSQL: {state.request.sql}\n"
            f"Intent: {intent}\nRule gaps: {gaps}",
            fallback={"gaps": gaps, "summary": "; ".join(gaps) or "Aligned"},
        )
        llm_gaps = as_str_list(llm_data.get("gaps", []))
        for g in llm_gaps:
            if g and g not in gaps:
                gaps.append(g)

        state.alignment_gaps = gaps
        state.phase_log.append(f"Alignment: {len(gaps)} gap(s) found")
        return state
