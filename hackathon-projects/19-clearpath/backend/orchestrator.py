"""Orchestrator — wires the pipeline and emits an ordered audit trail.

Flow:  planner -> classifier -> (dg_tree + duty_calc + screening)
       -> verifier over all citations -> policy_gate (FINAL)

Produces a CompliancePackage plus an ORDERED list of AuditEvents. The policy gate's
verdict is final; nothing downstream may override it.
"""
from __future__ import annotations

from typing import Callable, List, Optional

from models import (
    AuditEvent,
    CompliancePackage,
    NeedsInput,
    ProductProfile,
)
from nebius_client import CLASSIFIER_MODEL, PLANNER_MODEL, VERIFIER_MODEL

import audit_chain
import decisions_db
from agents import classifier, planner, verifier
from engines import dg_tree, duty_calc, policy_gate, screening


class _Audit:
    def __init__(
        self,
        emit: Optional[Callable[[AuditEvent], None]] = None,
        chain: Optional["audit_chain.AuditChain"] = None,
    ) -> None:
        self.events: List[AuditEvent] = []
        self._seq = 0
        self._emit = emit
        self._chain = chain

    def add(self, stage: str, actor: str, event: str, citation: Optional[str] = None) -> None:
        self._seq += 1
        ev = AuditEvent(seq=self._seq, stage=stage, actor=actor, event=event, citation=citation)
        self.events.append(ev)
        if self._chain is not None:
            self._chain.append(ev.model_dump())  # tamper-evident hash chain (additive)
        if self._emit is not None:
            self._emit(ev)  # push the event the moment it is produced (for live streaming)


def run(
    free_text: Optional[str] = None,
    emit: Optional[Callable[[AuditEvent], None]] = None,
    profile: Optional[ProductProfile] = None,
) -> CompliancePackage:
    """Run the pipeline. If `emit` is given, each AuditEvent is pushed to it as it is
    produced, enabling the UI to stream the audit feed one line at a time.

    ADDITIVE: if `profile` is supplied (structured intake), the planner LLM step is skipped
    and the given profile is used directly. Everything after the profile is built — the
    classifier, engines, verifier and policy gate — is completely unchanged. When `profile`
    is None the behaviour is byte-identical to before (planner parses `free_text`).
    """
    # Tamper-evident hash chain over the SAME audit events (additive; nothing downstream
    # reads it back). Registered as the "last" chain so /audit-verify can check it.
    chain = audit_chain.AuditChain()
    audit_chain.set_last(chain)
    audit = _Audit(emit, chain)

    # 1) Planner (SKIPPED when a structured profile is supplied) --------------
    if profile is None:
        planned = planner.plan(free_text or "")
        if isinstance(planned, NeedsInput):
            audit.add("plan", PLANNER_MODEL, f"needs_input: {planned.question}")
            return CompliancePackage(needs_input=planned, audit=audit.events, audit_chain=chain.get_chain())
        profile = planned
        audit.add(
            "plan",
            PLANNER_MODEL,
            f"Built ProductProfile: {profile.description!r}, {profile.origin}->{profile.destination} "
            f"by {profile.transport_mode}, consignee {profile.consignee!r}",
        )
    else:
        audit.add(
            "plan",
            "structured/intake",
            f"Structured ProductProfile (planner skipped): {profile.description!r}, "
            f"{profile.origin}->{profile.destination} by {profile.transport_mode}, "
            f"consignee {profile.consignee!r}",
        )

    # 2) Classifier -----------------------------------------------------------
    classification = classifier.classify(profile)
    audit.add(
        "classify",
        CLASSIFIER_MODEL,
        f"HTS {classification.code} @ confidence {classification.confidence:.2f}; "
        f"GRI path: {' -> '.join(classification.gri_path) or '(none)'}",
    )
    for c in classification.citations:
        audit.add("classify", CLASSIFIER_MODEL, f"cited: {c.claim}", citation=c.source_ref)

    # 3) Deterministic engines: dg_tree + duty_calc + screening ---------------
    dg = dg_tree.evaluate(profile)
    audit.add(
        "dangerous_goods",
        "engine/dg_tree",
        f"regulated={dg.regulated}"
        + (f", {dg.un}/{dg.pi}" + (f" Section {dg.section}" if dg.section else "") if dg.regulated else "")
        + (f" — {dg.reason}" if dg.reason else ""),
    )

    duty = duty_calc.evaluate(profile)
    audit.add(
        "duty",
        "engine/duty_calc",
        f"lane={duty.lane}, duty={duty.duty_pct}%, vat={duty.vat_pct}%",
    )

    screen_res = screening.screen(profile.consignee)
    audit.add(
        "screening",
        "engine/screening",
        f"hit={screen_res.hit}" + (f", matched {screen_res.matched_entity!r}" if screen_res.hit else ""),
        citation=screen_res.source_ref if screen_res.hit else None,
    )

    # 4) Verifier over ALL citations -----------------------------------------
    citation_checks = verifier.verify_all(classification.citations)
    for chk in citation_checks:
        audit.add(
            "verify",
            VERIFIER_MODEL,
            f"supported={chk.supported}: {chk.claim} — {chk.reason}",
            citation=chk.source_ref,
        )

    # 5) Policy gate — FINAL authority ---------------------------------------
    verdict = policy_gate.evaluate(profile, classification, screen_res, citation_checks)
    audit.add(
        "policy_gate",
        "engine/policy_gate",
        f"verdict={verdict.verdict}" + (f" (fired {verdict.fired_rule})" if verdict.fired_rule else " (default)"),
        citation=verdict.citation,
    )

    pkg = CompliancePackage(
        profile=profile,
        classification=classification,
        dg=dg,
        duty=duty,
        screening=screen_res,
        citation_checks=citation_checks,
        verdict=verdict,
        audit=audit.events,
        audit_chain=chain.get_chain(),
    )

    # Side-channel audit log — happens AFTER the verdict is final and is never read back
    # into the decision path. Fully guarded: a logging failure cannot break the run or
    # alter the verdict. (decisions_db is not an engine and not imported by engines/.)
    try:
        decisions_db.log_decision(
            product_desc=profile.description,
            origin=profile.origin,
            destination=profile.destination,
            transport_mode=profile.transport_mode,
            hts_code=classification.code,
            verdict=verdict.verdict,
            fired_rule=verdict.fired_rule,
            dg_un=dg.un,
            duty_pct=duty.duty_pct,
            vat_pct=duty.vat_pct,
            screening_hit=screen_res.hit,
            matched_entity=screen_res.matched_entity,
            screening_source=screen_res.source,
            consignee=profile.consignee,
        )
    except Exception:  # noqa: BLE001 — belt-and-suspenders; log_decision already swallows
        pass

    return pkg
