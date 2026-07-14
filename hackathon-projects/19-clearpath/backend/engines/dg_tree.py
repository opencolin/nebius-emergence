"""Dangerous-goods decision tree — pure, deterministic.

NO LLM/openai imports allowed in this module (see CLAUDE.md HARD INVARIANT).
"""
from __future__ import annotations

from models import DGResult, ProductProfile

# Chemistries treated as the lithium-ion family (li-po is a lithium-ion battery).
_LITHIUM_ION = {"li-ion", "li_ion", "lithium-ion", "lithium ion", "li-po", "li_po", "lipo", "lithium-polymer", "li-polymer"}


def _is_lithium_ion(chemistry: str | None) -> bool:
    if not chemistry:
        return False
    return chemistry.strip().lower() in _LITHIUM_ION


def evaluate(profile: ProductProfile) -> DGResult:
    b = profile.battery

    # No battery -> not regulated.
    if not b.present:
        return DGResult(regulated=False, reason="No battery present.")

    lithium = _is_lithium_ion(b.chemistry)

    # Lithium-ion contained in equipment.
    if lithium and b.config == "installed_in_equipment":
        if b.wh_total is not None and b.wh_total <= 100:
            return DGResult(
                regulated=True,
                un="UN3481",
                pi="PI967",
                section="II",
                marks=["lithium_battery_mark"],
                docs=["UN38.3 test summary"],
                reason="Lithium-ion battery installed in equipment, <= 100 Wh (PI967 Section II).",
            )
        return DGResult(
            regulated=True,
            un="UN3481",
            pi="PI967",
            reason="Lithium-ion battery installed in equipment, > 100 Wh (higher PI967 section applies).",
        )

    # Standalone lithium-ion cells/batteries.
    if b.config == "standalone_cells":
        return DGResult(
            regulated=True,
            un="UN3480",
            pi="PI965",
            reason="Standalone lithium-ion cells/batteries (UN3480, PI965).",
        )

    # Battery present but does not match a known regulated branch.
    return DGResult(
        regulated=True,
        reason="Battery present; configuration/chemistry not matched to a specific UN entry — review required.",
    )
