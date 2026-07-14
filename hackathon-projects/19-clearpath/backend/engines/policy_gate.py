"""Policy gate — the FINAL authority on the verdict.

Rules are evaluated IN ORDER; the first that fires wins. NO LLM may override this
verdict (see CLAUDE.md HARD INVARIANT). NO LLM/openai imports allowed in this module.
"""
from __future__ import annotations

from typing import List

from models import (
    ClassificationResult,
    CitationCheck,
    ProductProfile,
    ScreeningResult,
    Verdict,
)

CONFIDENCE_THRESHOLD = 0.80


def evaluate(
    profile: ProductProfile,
    classification: ClassificationResult,
    screening: ScreeningResult,
    citation_checks: List[CitationCheck],
) -> Verdict:
    b = profile.battery

    # HARD-02: standalone cells by air above the 30% SOC air-transport limit -> BLOCK.
    if (
        b.config == "standalone_cells"
        and profile.transport_mode == "air"
        and b.soc_pct is not None
        and b.soc_pct > 30
    ):
        return Verdict(
            verdict="BLOCK",
            fired_rule="HARD-02",
            citation="PI965 state-of-charge limit (max 30% SOC for UN3480 by air)",
        )

    # HARD-03: restricted-party screening hit OR screening could not be completed
    # (API error/timeout) -> escalate to a human. Uncertainty never auto-approves.
    if screening.hit:
        programs = f", programs: {', '.join(screening.programs)}" if screening.programs else ""
        country = f", country: {screening.country}" if screening.country else ""
        return Verdict(
            verdict="ESCALATE_TO_HUMAN",
            fired_rule="HARD-03",
            citation=(
                f"trade.gov CSL screening hit on '{screening.matched_entity}' "
                f"(source: {screening.source or 'CSL'}{programs}{country})"
            ),
        )
    if not screening.screened:
        return Verdict(
            verdict="ESCALATE_TO_HUMAN",
            fired_rule="HARD-03",
            citation=(
                "Screening could not be completed (uncertainty — never auto-approve): "
                f"{screening.error or 'unknown error'}"
            ),
        )

    # HARD-04: low classification confidence -> escalate.
    if classification.confidence < CONFIDENCE_THRESHOLD:
        return Verdict(
            verdict="ESCALATE_TO_HUMAN",
            fired_rule="HARD-04",
            citation=(
                f"Classification confidence {classification.confidence:.2f} "
                f"below {CONFIDENCE_THRESHOLD:.2f} threshold"
            ),
        )

    # HARD-05: escalate ONLY if the PRIMARY/decisive classification citation is unsupported.
    # An incidental supporting citation coming back unsupported no longer escalates — we
    # escalate when the classification itself isn't defensible, not on a soft citation.
    # (Narrowed, not removed: uncertainty on the decisive claim still escalates.)
    primary_ref = classification.primary_source_ref
    if not primary_ref and classification.citations:
        primary_ref = classification.citations[0].source_ref  # fallback: the lead citation
    if primary_ref:
        primary_chk = next((c for c in citation_checks if c.source_ref == primary_ref), None)
        if primary_chk is not None and not primary_chk.supported:
            return Verdict(
                verdict="ESCALATE_TO_HUMAN",
                fired_rule="HARD-05",
                citation=(
                    f"Primary/decisive classification citation unsupported "
                    f"(source {primary_chk.source_ref}): '{primary_chk.claim}' — {primary_chk.reason}"
                ),
            )

    # Default.
    return Verdict(verdict="APPROVE", fired_rule=None, citation=None)
