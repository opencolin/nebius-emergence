"""Phase 4-6: Generate hypotheses, validation SQL, and execute."""

from __future__ import annotations

from models.verification import VerificationState
from tools.adapters import get_adapter
from tools.check_evaluator import evaluate_result
from tools.validation_checks import generate_hypotheses, generate_validation_queries
from utils.sql_safety import is_safe_select


class ValidationRunner:
    name = "ValidationRunner"

    def __init__(self) -> None:
        self.adapter = get_adapter()

    def run(self, state: VerificationState) -> VerificationState:
        intent = state.intent
        parsed = state.parsed_sql
        if not intent or not parsed:
            return state

        state.hypotheses = generate_hypotheses(intent, parsed, state.alignment_gaps)
        schema_prefix = state.request.schema_fqn or "THELOOK_ECOMMERCE.THELOOK_ECOMMERCE"
        offline = state.request.data_source_mode.value == "offline"
        state.validation_queries = generate_validation_queries(
            state.request, intent, parsed, state.hypotheses, schema_prefix, offline=offline
        )

        # Execute original SQL as baseline
        safe, msg = is_safe_select(state.request.sql)
        if safe:
            try:
                state.baseline_result = self.adapter.execute(
                    state.request.sql, state.request.craft_connection
                )
            except Exception as e:
                state.baseline_result = None
                state.phase_log.append(f"Baseline query failed: {e}")

        for vq in state.validation_queries:
            ok, err = is_safe_select(vq.sql)
            if not ok:
                continue
            try:
                result = self.adapter.execute(vq.sql, state.request.craft_connection)
            except Exception as e:
                from models.verification import QueryResult
                result = QueryResult(error=str(e))
            check = evaluate_result(vq, result)
            state.check_results.append(check)

        if hasattr(self.adapter, "tool_calls"):
            state.mcp_tool_calls.extend(self.adapter.tool_calls)

        state.phase_log.append(
            f"Validation: {len(state.validation_queries)} queries, "
            f"{sum(1 for c in state.check_results if c.status.value == 'fail')} failures"
        )
        return state
