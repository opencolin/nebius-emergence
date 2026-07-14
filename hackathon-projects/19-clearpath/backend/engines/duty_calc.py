"""Duty/VAT calculator — pure, deterministic.

Task 1 supports only the EU-import lane (CN/HK -> DE), hardcoded.
NO LLM/openai imports allowed in this module.
"""
from __future__ import annotations

from models import DutyResult, ProductProfile

_EU_ORIGINS = {"cn", "hk"}


def evaluate(profile: ProductProfile) -> DutyResult:
    origin = (profile.origin or "").strip().lower()
    dest = (profile.destination or "").strip().lower()

    if origin in _EU_ORIGINS and dest == "de":
        return DutyResult(duty_pct=0.0, vat_pct=19.0, lane="CN/HK->DE")

    # Out of scope for task 1 — return an explicit, honest sentinel.
    return DutyResult(
        duty_pct=0.0,
        vat_pct=0.0,
        lane=f"UNSUPPORTED_LANE({profile.origin}->{profile.destination})",
    )
