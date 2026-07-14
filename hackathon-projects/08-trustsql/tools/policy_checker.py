"""Evaluate SQL against configurable data governance policies."""

from __future__ import annotations

import re
from typing import Any

from models.verification import CheckStatus
from utils.coerce import as_str


def _compile(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE | re.DOTALL)


def _matches_any(text: str, patterns: list[str]) -> bool:
    return any(_compile(p).search(text) for p in patterns)


def _triggered(policy: dict[str, Any], sql: str, question: str) -> bool:
    combined = f"{sql}\n{question}".lower()

    keywords = policy.get("trigger_keywords") or []
    if keywords and not any(as_str(k).lower() in combined for k in keywords):
        return False

    tables = policy.get("trigger_tables") or []
    if tables and not any(as_str(t).lower() in sql.lower() for t in tables):
        return False

    # Policy has no triggers — always applies
    if not keywords and not tables:
        return True

    return True


def _policy_violated(policy: dict[str, Any], sql: str) -> bool:
    exempt = policy.get("exempt_if_contains") or []
    if exempt and any(as_str(e).lower() in sql.lower() for e in exempt):
        return False

    forbidden = policy.get("forbidden_patterns") or []
    if forbidden and _matches_any(sql, forbidden):
        return True

    required_any = policy.get("required_any") or []
    if required_any and not any(as_str(r).lower() in sql.lower() for r in required_any):
        return True

    return False


def evaluate_data_policies(
    sql: str,
    business_question: str,
    policies_config: dict[str, Any] | None,
) -> tuple[CheckStatus, str, list[str], str]:
    """
    Check SQL against policies from config/data_policies.yaml.
    Returns (status, reasoning, evidence, recommendation).
    """
    if not policies_config:
        return CheckStatus.SKIP, "No data policies configured.", [], ""

    policies = policies_config.get("policies") or []
    if not policies:
        return CheckStatus.SKIP, "Policy file contains no rules.", [], ""

    org = policies_config.get("org_name", "Organization")
    violations: list[dict[str, Any]] = []
    passed: list[str] = []

    for policy in policies:
        if not _triggered(policy, sql, business_question):
            continue
        name = policy.get("name", policy.get("id", "policy"))
        if _policy_violated(policy, sql):
            violations.append(policy)
        else:
            passed.append(name)

    evidence = [
        f"**{org}** — {policies_config.get('framework', 'Policy')} pack v{policies_config.get('version', '?')}"
    ]
    for policy in policies:
        if _triggered(policy, sql, business_question):
            tsc = policy.get("soc2_tsc")
            tsc_label = f" [{tsc}]" if tsc else ""
            evidence.append(
                f"- **{policy.get('name')}**{tsc_label}: {policy.get('description', '').strip()}"
            )

    if not violations:
        if passed:
            reasoning = f"SQL complies with all {len(passed)} applicable {org} data policies."
        else:
            reasoning = f"No {org} policies were triggered for this query."
        return CheckStatus.PASS, reasoning, evidence, ""

    fail_count = sum(1 for v in violations if v.get("severity", "warn") == "fail")
    status = CheckStatus.FAIL if fail_count else CheckStatus.WARN
    names = ", ".join(f"'{v.get('name')}'" for v in violations)
    reasoning = (
        f"SQL violates {len(violations)} {org} policy rule(s): {names}."
    )
    recommendations = []
    for v in violations:
        tsc = v.get("soc2_tsc")
        prefix = f"[{tsc}] " if tsc else ""
        recommendations.append(f"{prefix}{v.get('name')}: {v.get('description', '').strip()}")
    return status, reasoning, evidence, " | ".join(recommendations)
