"""Restricted-party screening — LIVE trade.gov Consolidated Screening List (CSL).

Replaces the task-1 deterministic stub. NO LLM/openai imports allowed in this module.

Same signature as before — screen(consignee: str) -> ScreeningResult — so the
orchestrator and policy gate are unchanged. `screened` is False when the CSL API call
could not be completed (missing key / error / timeout); the policy gate treats that
uncertainty as an escalation, never an auto-approve.
"""
from __future__ import annotations

import os

import requests
from dotenv import load_dotenv  # dotenv is config, not LLM code — engine-safe

from models import ScreeningResult

load_dotenv()  # self-sufficient: don't depend on the LLM client to load backend/.env

CSL_URL = "https://data.trade.gov/consolidated_screening_list/v1/search"


def screen(consignee: str) -> ScreeningResult:
    key = os.environ.get("TRADE_GOV_API_KEY")
    if not key:
        return ScreeningResult(
            hit=False,
            screened=False,
            matched_entity=None,
            error="TRADE_GOV_API_KEY not set",
            source_ref="TRADE_GOV_CSL",
        )
    try:
        r = requests.get(
            CSL_URL,
            headers={"subscription-key": key},
            params={"name": consignee, "size": 5},
            timeout=10,
        )
        r.raise_for_status()
    except requests.RequestException as e:
        return ScreeningResult(
            hit=False,
            screened=False,
            matched_entity=None,
            error=str(e),
            source_ref="TRADE_GOV_CSL",
        )

    results = r.json().get("results", [])
    if results:
        top = results[0]
        addr = top.get("addresses") or [{}]
        return ScreeningResult(
            hit=True,
            screened=True,
            matched_entity=top.get("name"),
            source=top.get("source"),
            programs=top.get("programs") or [],
            country=addr[0].get("country"),
            source_ref="TRADE_GOV_CSL",
        )
    return ScreeningResult(
        hit=False,
        screened=True,
        matched_entity=None,
        source_ref="TRADE_GOV_CSL",
    )
