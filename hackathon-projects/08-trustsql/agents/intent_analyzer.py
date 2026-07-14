"""Phase 0-1: Resolve terms and extract business intent."""

from __future__ import annotations

import re

from models.verification import BusinessIntent, TermDefinition, VerificationState
from prompts.templates import INTENT_SYSTEM
from tools.adapters import get_adapter
from utils.coerce import as_str, as_str_list
from utils.llm_client import LLMClient

TERM_PATTERNS = [
    r"active\s+customers?",
    r"revenue",
    r"monthly",
    r"average",
    r"churn",
]


class IntentAnalyzer:
    name = "IntentAnalyzer"

    def __init__(self) -> None:
        self.llm = LLMClient()
        self.adapter = get_adapter()

    def run(self, state: VerificationState) -> VerificationState:
        question = state.request.business_question
        resolved: dict[str, TermDefinition] = {}

        for pattern in TERM_PATTERNS:
            match = re.search(pattern, question, re.IGNORECASE)
            if match:
                term = match.group(0)
                try:
                    resolved[term.lower()] = self.adapter.resolve_term(term)
                except Exception:
                    resolved[term.lower()] = TermDefinition(term=term)

        fallback = _regex_intent(question)
        fallback["resolved_terms"] = {k: {"definition": v.definition} for k, v in resolved.items()}

        llm_data = self.llm.complete_json(
            INTENT_SYSTEM,
            f"Business question: {question}\nResolved terms: {fallback.get('resolved_terms', {})}",
            fallback=fallback,
        )

        intent = BusinessIntent(
            metric=as_str(llm_data.get("metric", fallback.get("metric", ""))),
            aggregation=as_str(llm_data.get("aggregation", fallback.get("aggregation", ""))),
            entity_grain=as_str(llm_data.get("entity_grain", fallback.get("entity_grain", ""))),
            time_range=as_str(llm_data.get("time_range", fallback.get("time_range", ""))),
            required_filters=as_str_list(
                llm_data.get("required_filters", fallback.get("required_filters", []))
            ),
            assumptions=as_str_list(llm_data.get("assumptions", [])),
            resolved_terms=resolved,
        )
        state.intent = intent
        state.phase_log.append(f"Intent: metric={intent.metric}, grain={intent.entity_grain}, time={intent.time_range}")
        if hasattr(self.adapter, "tool_calls"):
            state.mcp_tool_calls.extend(self.adapter.tool_calls)
        return state


def _regex_intent(question: str) -> dict:
    q = question.lower()
    intent: dict = {
        "metric": "",
        "aggregation": "",
        "entity_grain": "",
        "time_range": "",
        "required_filters": [],
    }
    if "revenue" in q:
        intent["metric"] = "revenue"
    if "average" in q or "avg" in q:
        intent["aggregation"] = "average"
    if "monthly" in q:
        intent["entity_grain"] = "monthly"
    if "2025" in q:
        intent["time_range"] = "2025"
    if "active" in q:
        intent["required_filters"].append("active customer status filter")
    return intent
