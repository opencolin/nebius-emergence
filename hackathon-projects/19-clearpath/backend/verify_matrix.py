"""STEP D — backend verification for the Feasibility Matrix (no UI).

Prints the carrier x destination grid for the UN3481 (approve) product and the UN3480
(block / standalone-cells) product, then runs the what-if SOC override and prints the
changed grid. Profiles are built directly here (the matrix depends only on battery
config/chemistry/SOC) so verification is deterministic and needs no LLM.
"""
from __future__ import annotations

import time

from models import BatteryProfile, ProductProfile
from engines import matrix_solver

CARRIER_ORDER = ["fedex", "ups", "dhl_express", "postal"]
CODE = {"SHIP": "SHIP", "CONDITIONAL": "COND", "CLOSED": "CLSD"}


def _profile(desc, config, chem, wh, cells, soc):
    return ProductProfile(
        description=desc,
        battery=BatteryProfile(present=True, config=config, chemistry=chem, wh_total=wh, cells=cells, soc_pct=soc),
        transport_mode="air", origin="HK", destination="DE", value_usd=89, consignee="Meridian Retail GmbH",
    )


def print_grid(title, result):
    cells = {(c["carrier"], c["country"]): c for c in result["cells"]}
    countries = [c["country"] for c in result["cells"][: len(result["cells"]) // len(CARRIER_ORDER)]]
    print(f"\n{title}   [UN={result['un']}]")
    print("  " + "carrier \\ dest".ljust(14) + "".join(cc.ljust(6) for cc in countries))
    for ck in CARRIER_ORDER:
        label = matrix_solver._carriers()[ck]["label"]
        row = "".join(CODE.get(cells[(ck, cc)]["status"], "?").ljust(6) for cc in countries)
        print("  " + label.ljust(14) + row)
    s = result["summary"]
    co = result["cheapest_open"]
    co_s = f"{co['carrier_label']} · {co['country_label']} ({co['status']})" if co else "none"
    print(f"  summary: ship={s['ship']} conditional={s['conditional']} closed={s['closed']}  |  cheapest_open: {co_s}")
    # show the distinct unlock-conditions / close-reasons actually in play
    seen = set()
    notes = []
    for c in result["cells"]:
        key = (c["carrier"], c["status"], tuple(c["conditions"]), c["reason"])
        if key in seen:
            continue
        seen.add(key)
        if c["status"] == "CONDITIONAL":
            notes.append(f"    {c['carrier_label']} COND: {', '.join(c['conditions'])}")
        elif c["status"] == "CLOSED" and c["reason"]:
            notes.append(f"    {c['carrier_label']} CLSD ({c['country']}): {c['reason']}")
    for n in notes:
        print(n)


# --- grid 1: approve product (UN3481) --------------------------------------
approve = _profile("AI wearable pendant (installed li-po)", "installed_in_equipment", "li-po", 0.925, 1, 30)
g1 = matrix_solver.solve_matrix(approve)
print_grid("GRID 1 — APPROVE product: AI wearable pendant, installed li-po, SOC 30%", g1)

# --- grid 2: block product (UN3480 standalone cells), compliant baseline SOC 30% ---
block = _profile("Standalone 18650 lithium-ion cells", "standalone_cells", "li-ion", 200, 20, 30)
g2 = matrix_solver.solve_matrix(block)
print_grid("GRID 2 — BLOCK product: standalone 18650 cells, baseline SOC 30%", g2)

# --- grid 3: WHAT-IF SOC=80% on the UN3480 profile (engine-only, must be <500ms) ---
t0 = time.perf_counter()
g3 = matrix_solver.solve_matrix(_profile(block.description, "standalone_cells", "li-ion", 200, 20, 80))
whatif_ms = (time.perf_counter() - t0) * 1000
print_grid("GRID 3 — WHAT-IF SOC=80% (the v1 'block' product ships at 80%)", g3)
print(f"  (what-if solve time: {whatif_ms:.1f} ms — engine-only, no LLM)")

# --- assertions ------------------------------------------------------------
statuses = lambda g: {c["status"] for c in g["cells"]}
assert {"SHIP", "CONDITIONAL", "CLOSED"} <= statuses(g1), "UN3481 should be a mix of all three"
assert "SHIP" not in statuses(g2) and g2["summary"]["closed"] > g1["summary"]["closed"], "UN3480 should be redder"
flipped = {(c["carrier"], c["country"]): c["status"] for c in g3["cells"]}
assert all(flipped[("fedex", cc)] == "CLOSED" and flipped[("ups", cc)] == "CLOSED"
           for cc in [c["country"] for c in g3["cells"] if c["carrier"] == "fedex"]), "SOC=80 must close FedEx/UPS"
print("\nASSERTIONS PASS ✅  (UN3481 mixed, UN3480 redder, SOC=80 flips FedEx/UPS → CLOSED)")
