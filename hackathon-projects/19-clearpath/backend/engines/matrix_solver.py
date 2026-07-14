"""Feasibility matrix solver — pure, deterministic engine.

NO LLM/openai imports (same HARD INVARIANT as the other engines). It reuses the
existing dg_tree logic to derive the product's UN number, then resolves every
carrier x destination cell against the pinned demo rule data in rules/.

This module is NEW and isolated: it does not touch orchestrator, policy_gate, or any
other engine's behaviour.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Any, Dict, List, Optional

import yaml

from models import ProductProfile

from engines import dg_tree

_RULES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "rules")
_SOC_LIMIT = 30  # PI965 state-of-charge limit for standalone cells by air


@lru_cache(maxsize=1)
def _carriers() -> Dict[str, Any]:
    with open(os.path.join(_RULES_DIR, "carriers.yaml")) as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=1)
def _countries() -> Dict[str, Any]:
    with open(os.path.join(_RULES_DIR, "countries.yaml")) as f:
        return yaml.safe_load(f)


def _resolve_cell(
    carrier_key: str,
    carrier: Dict[str, Any],
    un: Optional[str],
    country_key: str,
    country: Dict[str, Any],
    profile: ProductProfile,
) -> Dict[str, Any]:
    rule = carrier.get(un) if un else None

    # a. base status from the carrier's rule for this UN number
    if rule is None:
        status = "CLOSED"
        conditions: List[str] = []
        reason: Optional[str] = f"No {carrier['label']} policy for {un or 'this product'}"
        service: Optional[str] = None
    else:
        status = rule["status"]
        conditions = list(rule.get("conditions", []))
        reason = rule.get("reason")
        service = rule.get("service")

    # b. postal lithium ban -> force CLOSED regardless of UN
    if carrier_key == "postal" and country.get("postal_lithium_ban"):
        status = "CLOSED"
        conditions = []
        reason = f"Postal lithium prohibited — {country['label']}"
        service = None

    # c. standalone cells over the 30% SOC air limit -> force CLOSED (powers the SOC slider)
    if un == "UN3480" and status == "CONDITIONAL" and (profile.battery.soc_pct or 0) > _SOC_LIMIT:
        status = "CLOSED"
        conditions = []
        reason = (
            f"SOC {profile.battery.soc_pct:g}% exceeds 30% limit for standalone cells by air (PI965)"
        )
        service = None

    return {
        "carrier": carrier_key,
        "carrier_label": carrier["label"],
        "country": country_key,
        "country_label": country["label"],
        "flag": country.get("flag", ""),
        "un": un,
        "status": status,
        "conditions": conditions,
        "reason": reason,
        "service": service,
    }


def solve_matrix(profile: ProductProfile) -> Dict[str, Any]:
    """Resolve the full carrier x destination feasibility grid for a product profile.

    Reuses dg_tree to derive the UN number (installed li-ion -> UN3481,
    standalone cells -> UN3480). Pure and fast (<500ms); safe for the what-if slider.
    """
    dg = dg_tree.evaluate(profile)
    un = dg.un  # "UN3481" | "UN3480" | None

    carriers = _carriers()
    countries = _countries()

    cells: List[Dict[str, Any]] = []
    ship = conditional = closed = 0
    cheapest: Optional[Dict[str, Any]] = None

    for carrier_key, carrier in carriers.items():
        for country_key, country in countries.items():
            cell = _resolve_cell(carrier_key, carrier, un, country_key, country, profile)
            cells.append(cell)
            if cell["status"] == "SHIP":
                ship += 1
            elif cell["status"] == "CONDITIONAL":
                conditional += 1
            else:
                closed += 1

            # cheapest_open: lowest cost_index among open cells; SHIP beats CONDITIONAL
            if cell["status"] != "CLOSED":
                rank = (0 if cell["status"] == "SHIP" else 1, carrier.get("cost_index", 99))
                if cheapest is None or rank < cheapest["_rank"]:
                    cheapest = {**cell, "_rank": rank}

    cheapest_open = None
    if cheapest is not None:
        cheapest_open = {k: v for k, v in cheapest.items() if k != "_rank"}

    return {
        "un": un,
        "cells": cells,
        "summary": {"ship": ship, "conditional": conditional, "closed": closed},
        "cheapest_open": cheapest_open,
    }
