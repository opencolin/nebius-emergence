"""Acceptance harness — run the 3 demo shipments through the orchestrator, print each
verdict + fired rule + full audit trail, and ASSERT the expected outcomes.

Expected:
  approve  -> APPROVE
  block    -> BLOCK        (HARD-02)
  escalate -> ESCALATE_TO_HUMAN (HARD-03)
"""
from __future__ import annotations

import json
import os
import sys

import orchestrator
from nebius_client import telemetry_summary

DATA = os.path.join(os.path.dirname(__file__), "data", "demo_products.json")

BAR = "=" * 78


def run_case(case: dict) -> tuple[bool, str]:
    print(f"\n{BAR}\nCASE: {case['id']}  (expect {case['expect_verdict']}"
          + (f" / {case['expect_rule']}" if case["expect_rule"] else "") + ")\n" + BAR)

    pkg = orchestrator.run(case["query"])

    if pkg.needs_input:
        print(f"  needs_input: {pkg.needs_input.question}")
        got_verdict, got_rule = "NEEDS_INPUT", None
    else:
        v = pkg.verdict
        got_verdict, got_rule = v.verdict, v.fired_rule
        print(f"  PROFILE   : {pkg.profile.description!r}")
        print(f"  BATTERY   : config={pkg.profile.battery.config}, chem={pkg.profile.battery.chemistry}, "
              f"wh={pkg.profile.battery.wh_total}, soc={pkg.profile.battery.soc_pct}%")
        print(f"  CLASSIFY  : {pkg.classification.code} @ {pkg.classification.confidence:.2f}")
        print(f"  DG        : regulated={pkg.dg.regulated} {pkg.dg.un or ''} {pkg.dg.pi or ''} "
              f"{('Sec '+pkg.dg.section) if pkg.dg.section else ''}".rstrip())
        print(f"  DUTY      : {pkg.duty.lane} duty={pkg.duty.duty_pct}% vat={pkg.duty.vat_pct}%")
        print(f"  SCREENING : hit={pkg.screening.hit} {pkg.screening.matched_entity or ''}".rstrip())
        print(f"  VERIFY    : {sum(c.supported for c in pkg.citation_checks)}/"
              f"{len(pkg.citation_checks)} citations supported")
        print(f"  >>> VERDICT: {got_verdict}"
              + (f"  (fired {got_rule})" if got_rule else "")
              + (f"\n      cite: {v.citation}" if v.citation else ""))

    print("\n  AUDIT TRAIL:")
    for e in pkg.audit:
        cite = f"   [cite: {e.citation}]" if e.citation else ""
        print(f"    {e.seq:>2}. {e.stage:<15} {e.actor:<32} {e.event}{cite}")

    # Assertions
    ok = got_verdict == case["expect_verdict"]
    if case["expect_rule"] is not None:
        ok = ok and got_rule == case["expect_rule"]
    status = "PASS" if ok else "FAIL"
    detail = f"got {got_verdict}" + (f"/{got_rule}" if got_rule else "")
    print(f"\n  [{status}] expected {case['expect_verdict']}"
          + (f"/{case['expect_rule']}" if case["expect_rule"] else "")
          + f" — {detail}")
    return ok, detail


def main() -> int:
    with open(DATA) as f:
        cases = json.load(f)

    results = []
    for case in cases:
        ok, detail = run_case(case)
        results.append((case["id"], ok, detail))

    print(f"\n{BAR}\nTELEMETRY: {telemetry_summary()}\n{BAR}")
    print("SUMMARY:")
    all_ok = True
    for cid, ok, detail in results:
        all_ok = all_ok and ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {cid:<10} {detail}")

    # Hard asserts (acceptance criterion).
    by_id = {cid: ok for cid, ok, _ in results}
    assert by_id.get("approve"), "approve case did not APPROVE"
    assert by_id.get("block"), "block case did not BLOCK/HARD-02"
    assert by_id.get("escalate"), "escalate case did not ESCALATE/HARD-03"

    print("\nALL THREE CASES CORRECT. ✅")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
