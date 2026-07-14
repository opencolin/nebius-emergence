"""Pydantic models for ClearPath — the shared data contract across agents & engines.

This module imports ONLY pydantic + stdlib. It is safe for engines/ to import
(engines must never touch any LLM/openai code — see CLAUDE.md HARD INVARIANT).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- #
# Product profile (planner output)
# --------------------------------------------------------------------------- #
class BatteryProfile(BaseModel):
    present: bool = Field(..., description="Is a battery present at all?")
    config: Optional[str] = Field(
        None,
        description='One of "installed_in_equipment" | "standalone_cells" | null',
    )
    chemistry: Optional[str] = Field(
        None, description='e.g. "li-ion", "li-po", "li-metal"'
    )
    wh_total: Optional[float] = Field(None, description="Total watt-hours")
    cells: Optional[int] = Field(None, description="Number of cells")
    soc_pct: Optional[float] = Field(None, description="State of charge, percent 0-100")


class ProductProfile(BaseModel):
    description: str
    battery: BatteryProfile
    transport_mode: str = Field(..., description='e.g. "air", "ocean", "road"')
    origin: str = Field(..., description="Country/territory of origin, e.g. CN, HK")
    destination: str = Field(..., description="Destination country, e.g. DE")
    value_usd: float
    consignee: str


class NeedsInput(BaseModel):
    """Returned by the planner when a REQUIRED field is missing. Never guess."""

    needs_input: bool = True
    question: str


# --------------------------------------------------------------------------- #
# Classification (classifier output) + citation verification (verifier output)
# --------------------------------------------------------------------------- #
class Citation(BaseModel):
    claim: str = Field(..., description="A specific factual/legal claim")
    source_ref: str = Field(
        ..., description="Key into pinned_corpus.CORPUS that backs the claim"
    )


class ClassificationResult(BaseModel):
    code: str = Field(..., description="HTS/HS code, e.g. 8517.62.00")
    confidence: float = Field(..., ge=0.0, le=1.0)
    gri_path: List[str] = Field(
        default_factory=list, description="Explicit General Rules of Interpretation walk"
    )
    citations: List[Citation] = Field(default_factory=list)
    primary_source_ref: Optional[str] = Field(
        None,
        description=(
            "source_ref of the SINGLE decisive citation that places the goods in `code`. "
            "The policy gate escalates (HARD-05) only if THIS citation is unsupported."
        ),
    )


class CitationCheck(BaseModel):
    """Verifier output for a single citation."""

    claim: str
    source_ref: str
    supported: bool
    reason: str


# --------------------------------------------------------------------------- #
# Deterministic engine outputs
# --------------------------------------------------------------------------- #
class DGResult(BaseModel):
    regulated: bool
    un: Optional[str] = None
    pi: Optional[str] = None
    section: Optional[str] = None
    marks: List[str] = Field(default_factory=list)
    docs: List[str] = Field(default_factory=list)
    reason: Optional[str] = None


class DutyResult(BaseModel):
    duty_pct: float
    vat_pct: float
    lane: Optional[str] = None


class ScreeningResult(BaseModel):
    hit: bool
    screened: bool = True  # False when the CSL API call failed (error/timeout)
    matched_entity: Optional[str] = None
    source: Optional[str] = None  # CSL list the hit came from (e.g. "SDN List")
    programs: List[str] = Field(default_factory=list)
    country: Optional[str] = None
    error: Optional[str] = None
    source_ref: Optional[str] = None


class Verdict(BaseModel):
    verdict: str = Field(..., description="APPROVE | BLOCK | ESCALATE_TO_HUMAN")
    fired_rule: Optional[str] = Field(None, description="e.g. HARD-02, or None for default")
    citation: Optional[str] = None


# --------------------------------------------------------------------------- #
# Audit trail + final package
# --------------------------------------------------------------------------- #
class AuditEvent(BaseModel):
    seq: int
    stage: str
    actor: str = Field(..., description='Model name or "engine/<name>"')
    event: str
    citation: Optional[str] = None


class CompliancePackage(BaseModel):
    profile: Optional[ProductProfile] = None
    needs_input: Optional[NeedsInput] = None
    classification: Optional[ClassificationResult] = None
    dg: Optional[DGResult] = None
    duty: Optional[DutyResult] = None
    screening: Optional[ScreeningResult] = None
    citation_checks: List[CitationCheck] = Field(default_factory=list)
    verdict: Optional[Verdict] = None
    audit: List[AuditEvent] = Field(default_factory=list)
    # Tamper-evident hash chain over the same audit events (additive; see audit_chain.py).
    audit_chain: List[Dict[str, Any]] = Field(default_factory=list)
