"""Phase 7-9: Score, reason, and build report."""

from __future__ import annotations

from models.verification import (
    CheckStatus,
    DimensionScore,
    VerificationCard,
    VerificationReport,
    VerificationState,
)
from prompts.templates import CORRECTED_SQL_SYSTEM, EVIDENCE_SYSTEM
from tools.business_rules import evaluate_business_rules
from tools.policy_checker import evaluate_data_policies
from utils.debug_log import debug_log
from utils.llm_client import LLMClient


DIMENSION_MAP = {
    "business_intent": ("business_intent", "Business Intent Alignment"),
    "missing_filters": ("business_intent", "Business Intent Alignment"),
    "join_cardinality": ("join_correctness", "Join Validation"),
    "aggregation": ("aggregation", "Aggregation"),
    "granularity": ("aggregation", "Aggregation"),
    "business_rules": ("business_rules", "Business Rules"),
    "baseline": ("performance", "Performance"),
}


class ReportBuilder:
    name = "ReportBuilder"

    def __init__(self) -> None:
        self.llm = LLMClient()
        self._weights = self._load_weights()

    def _load_weights(self) -> dict:
        from config.settings import get_settings
        dims = get_settings().confidence_weights.get("dimensions", {})
        return {
            "business_intent": dims.get("business_intent", {}).get("weight", 0.22),
            "join_correctness": dims.get("join_correctness", {}).get("weight", 0.18),
            "aggregation": dims.get("aggregation", {}).get("weight", 0.18),
            "business_rules": dims.get("business_rules", {}).get("weight", 0.12),
            "policy_compliance": dims.get("policy_compliance", {}).get("weight", 0.10),
            "data_quality": dims.get("data_quality", {}).get("weight", 0.10),
            "performance": dims.get("performance", {}).get("weight", 0.10),
        }

    def run(self, state: VerificationState) -> VerificationState:
        dim_results = self._compute_dimension_scores(state)
        state.dimension_scores = dim_results

        overall = sum(d.weight * d.score for d in dim_results)
        state.confidence_score = round(overall, 1)

        thresholds = self._thresholds()
        if state.confidence_score >= thresholds["green"]:
            label = "High Confidence"
        elif state.confidence_score >= thresholds["yellow"]:
            label = "Moderate Confidence"
        else:
            label = "Low Confidence"

        evidence_summary = [
            f"{c.check_type}: {c.status.value} — {c.reasoning}"
            for c in state.check_results
        ]
        llm_evidence = self.llm.complete_json(
            EVIDENCE_SYSTEM,
            f"Question: {state.request.business_question}\nGaps: {state.alignment_gaps}\n"
            f"Results: {evidence_summary}",
            fallback={"summary": f"Confidence {state.confidence_score}%", "card_notes": {}},
        )

        corrected = self.llm.complete_json(
            CORRECTED_SQL_SYSTEM,
            f"Question: {state.request.business_question}\n"
            f"Original SQL:\n{state.request.sql}\n"
            f"Issues: {state.alignment_gaps}\n"
            f"Check results: {evidence_summary}\n"
            f"Schema: {state.request.schema_fqn}",
            fallback=None,
        )

        from tools.sql_corrector import build_corrected_sql, remaining_issues

        rule_sql, rule_explanation, rule_source = build_corrected_sql(
            state.request,
            state.intent,
            state.alignment_gaps,
            state.check_results,
        )

        llm_sql = (corrected or {}).get("corrected_sql", "") if corrected else ""
        llm_explanation = (corrected or {}).get("explanation", "") if corrected else ""

        # Prefer template corrections; else LLM if it differs; else incremental rules
        if rule_source == "template":
            state.corrected_sql = rule_sql
            correction_source = "template"
            correction_explanation = rule_explanation
        elif llm_sql and llm_sql.strip() != state.request.sql.strip():
            state.corrected_sql = llm_sql
            correction_source = "llm"
            correction_explanation = llm_explanation or "LLM-generated correction"
        else:
            state.corrected_sql = rule_sql
            correction_source = "rules"
            correction_explanation = rule_explanation

        post_gaps = remaining_issues(state.request, state.intent, state.corrected_sql or "")
        corrected_valid = len(post_gaps) == 0
        if corrected_valid:
            corrected_notes = "Corrected SQL addresses all detected alignment and business-rule issues."
        else:
            corrected_notes = "Remaining issues in corrected SQL: " + "; ".join(post_gaps)

        # region agent log
        debug_log(
            "report_builder.py:corrected_sql",
            "corrected sql generation",
            {
                "source": correction_source,
                "template_used": rule_source == "template",
                "llm_changed": bool(llm_sql and llm_sql.strip() != state.request.sql.strip()),
                "post_gaps": post_gaps,
                "corrected_valid": corrected_valid,
                "sql_preview": (state.corrected_sql or "")[:200],
            },
            hypothesis_id="H1",
            run_id="post-fix-v2",
        )
        # endregion

        cards = self._build_cards(dim_results, state)
        for card in cards:
            notes = llm_evidence.get("card_notes", {}).get(card.dimension, {})
            # region agent log
            if card.dimension == "business_rules":
                debug_log(
                    "report_builder.py:llm_card_notes",
                    "LLM card_notes for business_rules",
                    {
                        "has_notes": bool(notes),
                        "notes_keys": list(notes.keys()) if notes else [],
                        "card_reasoning_before": card.reasoning[:120],
                    },
                    hypothesis_id="H4",
                )
            # endregion
            if notes.get("reasoning"):
                card.reasoning = notes["reasoning"]
            if notes.get("recommendation"):
                card.recommendation = notes["recommendation"]

        state.report = VerificationReport(
            confidence_score=state.confidence_score,
            confidence_label=label,
            cards=cards,
            corrected_sql=state.corrected_sql or state.request.sql,
            summary=llm_evidence.get("summary", f"Overall confidence: {state.confidence_score}%"),
            original_sql=state.request.sql,
            business_question=state.request.business_question,
            phase_log=state.phase_log,
            mcp_tool_calls=list(dict.fromkeys(state.mcp_tool_calls)),
            correction_source=correction_source,
            correction_explanation=correction_explanation,
            corrected_sql_valid=corrected_valid,
            corrected_sql_notes=corrected_notes,
            sql_source=state.request.sql_source.value,
            generated_sql_explanation=(
                state.request.generated_meta.explanation if state.request.generated_meta else ""
            ),
            generated_sql_assumptions=(
                list(state.request.generated_meta.assumptions) if state.request.generated_meta else []
            ),
        )
        state.phase_log.append(f"Report complete: {state.confidence_score}% ({label})")
        return state

    def _thresholds(self) -> dict:
        from config.settings import get_settings
        t = get_settings().confidence_weights.get("thresholds", {})
        return {"green": t.get("green", 80), "yellow": t.get("yellow", 50)}

    def _compute_dimension_scores(self, state: VerificationState) -> list[DimensionScore]:
        from config.settings import get_settings

        dim_checks: dict[str, list] = {k: [] for k in self._weights}
        dim_checks["data_quality"] = []
        dim_checks["business_rules"] = []
        dim_checks["policy_compliance"] = []

        for check in state.check_results:
            dim_key, label = DIMENSION_MAP.get(check.check_type, ("business_intent", "Business Intent"))
            dim_checks.setdefault(dim_key, []).append(check)

        if state.alignment_gaps:
            dim_checks["business_intent"].append(state.alignment_gaps)

        if state.intent and state.intent.resolved_terms:
            br_status, br_reasoning, br_evidence, br_rec = evaluate_business_rules(
                state.intent.resolved_terms,
                state.request.sql,
            )
            dim_checks["business_rules"].append(
                {
                    "status": br_status,
                    "reasoning": br_reasoning,
                    "evidence": br_evidence,
                    "recommendation": br_rec,
                }
            )
            # region agent log
            debug_log(
                "report_builder.py:business_rules_evaluated",
                "business rules evaluated with formatter",
                {
                    "status": br_status.value,
                    "reasoning_preview": br_reasoning[:120],
                    "evidence_count": len(br_evidence),
                    "evidence_sample": br_evidence[0][:80] if br_evidence else "",
                },
                hypothesis_id="H3",
                run_id="post-fix",
            )
            # endregion

        policy_status, policy_reasoning, policy_evidence, policy_rec = evaluate_data_policies(
            state.request.sql,
            state.request.business_question,
            get_settings().data_policies,
        )
        if policy_status != CheckStatus.SKIP:
            dim_checks["policy_compliance"].append(
                {
                    "status": policy_status,
                    "reasoning": policy_reasoning,
                    "evidence": policy_evidence,
                    "recommendation": policy_rec,
                }
            )

        labels = {
            "business_intent": "Business Intent Alignment",
            "join_correctness": "Join Validation",
            "aggregation": "Aggregation",
            "business_rules": "Business Rules",
            "policy_compliance": "Policy Verification",
            "data_quality": "Data Quality",
            "performance": "Performance",
        }

        scores: list[DimensionScore] = []
        for dim, weight in self._weights.items():
            checks = dim_checks.get(dim, [])
            penalty = 0
            evidence: list[str] = []
            val_sql = ""
            recommendation = ""
            reasoning = ""
            worst = CheckStatus.PASS

            for item in checks:
                if isinstance(item, dict) and "status" in item:
                    if item["status"] == CheckStatus.FAIL:
                        penalty += 40
                        worst = CheckStatus.FAIL
                    elif item["status"] == CheckStatus.WARN:
                        penalty += 20
                        if worst != CheckStatus.FAIL:
                            worst = CheckStatus.WARN
                    elif item["status"] == CheckStatus.PASS and worst == CheckStatus.PASS:
                        worst = CheckStatus.PASS
                    evidence.extend(item.get("evidence", []))
                    if item.get("reasoning"):
                        reasoning = item["reasoning"]
                    if item.get("recommendation"):
                        recommendation = item["recommendation"]
                elif hasattr(item, "status"):
                    if item.status == CheckStatus.FAIL:
                        penalty += 40
                        worst = CheckStatus.FAIL
                    elif item.status == CheckStatus.WARN:
                        penalty += 20
                        if worst != CheckStatus.FAIL:
                            worst = CheckStatus.WARN
                    evidence.append(item.reasoning)
                    if item.validation_sql:
                        val_sql = item.validation_sql
                    if item.recommendation:
                        recommendation = item.recommendation
                elif isinstance(item, list):
                    penalty += min(len(item) * 10, 30)
                    if worst == CheckStatus.PASS:
                        worst = CheckStatus.WARN
                    evidence.extend(str(x) for x in item[:3])

            score = max(0, 100 - penalty)
            final_reasoning = reasoning if reasoning else (evidence[0] if evidence else "No issues detected")
            scores.append(
                DimensionScore(
                    dimension=dim,
                    label=labels.get(dim, dim),
                    weight=weight,
                    score=score,
                    status=worst,
                    reasoning=final_reasoning,
                    evidence=evidence,
                    validation_sql=val_sql,
                    recommendation=recommendation,
                )
            )
        return scores

    def _build_cards(self, dims: list[DimensionScore], state: VerificationState) -> list[VerificationCard]:
        cards = []
        for d in dims:
            preview = ""
            for c in state.check_results:
                dim_key, _ = DIMENSION_MAP.get(c.check_type, ("", ""))
                if dim_key == d.dimension and c.query_result.rows:
                    preview = c.query_result.summary()
                    break
            cards.append(
                VerificationCard(
                    dimension=d.dimension,
                    label=d.label,
                    status=d.status,
                    score=d.score,
                    reasoning=d.reasoning,
                    evidence=d.evidence,
                    validation_sql=d.validation_sql,
                    results_preview=preview,
                    recommendation=d.recommendation,
                )
            )
        return cards
