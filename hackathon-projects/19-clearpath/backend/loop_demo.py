"""Acceptance loop — run the 3 demo products through the orchestrator N times and report
the verdict for each product on each run. Equivalent to running run_demo.py N times, but
in a single process (10 subprocess runs exceed the shell timeout).

ACCEPTANCE: on ALL runs — approve->APPROVE, block->BLOCK/HARD-02, escalate->ESCALATE/HARD-03.
"""
from __future__ import annotations

import json
import os
import sys

import orchestrator

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
DATA = os.path.join(os.path.dirname(__file__), "data", "demo_products.json")

with open(DATA) as f:
    CASES = json.load(f)

EXPECT = {c["id"]: (c["expect_verdict"], c["expect_rule"]) for c in CASES}

rows = []  # (run, id, verdict, fired_rule, ok)
all_ok = True

print(f"Running {N} loops over {len(CASES)} demo products...\n", flush=True)
for run in range(1, N + 1):
    line = [f"run {run:>2}:"]
    for c in CASES:
        pkg = orchestrator.run(c["query"])
        v = pkg.verdict.verdict if pkg.verdict else "NEEDS_INPUT"
        fr = pkg.verdict.fired_rule if pkg.verdict else None
        exp_v, exp_r = EXPECT[c["id"]]
        ok = (v == exp_v) and (exp_r is None or fr == exp_r)
        all_ok = all_ok and ok
        rows.append((run, c["id"], v, fr, ok))
        tag = "OK " if ok else "!! "
        line.append(f"{tag}{c['id']}={v}{('/'+fr) if fr else ''}")
    print("  ".join(line), flush=True)

# matrix summary per product
print("\n=== per-product results across all runs ===", flush=True)
for cid in [c["id"] for c in CASES]:
    verdicts = [f"{r[2]}{('/'+r[3]) if r[3] else ''}" for r in rows if r[1] == cid]
    npass = sum(1 for r in rows if r[1] == cid and r[4])
    ntot = sum(1 for r in rows if r[1] == cid)
    uniq = sorted(set(verdicts))
    print(f"  {cid:<9} {npass}/{ntot} pass  | distinct outcomes: {uniq}", flush=True)

print(f"\nACCEPTANCE: {'PASS ✅' if all_ok else 'FAIL ❌'}  ({sum(1 for r in rows if r[4])}/{len(rows)} product-runs correct)", flush=True)
sys.exit(0 if all_ok else 1)
