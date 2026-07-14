"""FastAPI layer for the ClearPath UI.

This does NOT reimplement any compliance logic — it CALLS orchestrator.run() and
streams the audit events (Server-Sent Events) as they are produced, so the UI can
reveal the audit feed one line at a time.

Endpoints:
  GET  /demo-products  -> the 3 hardcoded demo shipments (for the quick-load buttons)
  GET  /corpus         -> the pinned regulation text (for clickable citation drawers)
  POST /run            -> {id?|text?} -> text/event-stream of the live run
"""
from __future__ import annotations

import io
import json
import os
import queue
import threading
import time
from typing import Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import audit_chain
import auth
import checks_db
import orchestrator
from nebius_client import (
    CLASSIFIER_MODEL,
    PLANNER_MODEL,
    TELEMETRY,
    VERIFIER_MODEL,
    chat,
    parse_json,
    reset_telemetry,
    telemetry_summary,
)
from pinned_corpus import CORPUS

# Feasibility Matrix feature (new + isolated) — planner reuse + pure solver engine.
from models import NeedsInput, ProductProfile
from agents import planner
from engines import matrix_solver

# MSDS ingestion feature (new + isolated) — PDF text extraction + planner reuse.
from pypdf import PdfReader

app = FastAPI(title="ClearPath API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_DATA = os.path.join(os.path.dirname(__file__), "data", "demo_products.json")
_ROLE_BY_MODEL = {PLANNER_MODEL: "planner", CLASSIFIER_MODEL: "classifier", VERIFIER_MODEL: "verifier"}

# Delay (s) between streamed frames so the reveal reads one-by-one even for the
# instantaneous deterministic-engine events. LLM steps space themselves out naturally.
_FRAME_DELAY = 0.14


def _load_demo() -> list[dict]:
    with open(_DATA) as f:
        return json.load(f)


@app.get("/demo-products")
def demo_products() -> list[dict]:
    return _load_demo()


@app.get("/corpus")
def corpus() -> dict:
    out = {k: v for k, v in CORPUS.items()}
    # Synthetic entry so a TRADE_GOV_CSL citation chip is also explainable in the drawer.
    out["TRADE_GOV_CSL"] = {
        "source": "trade.gov Consolidated Screening List (live API)",
        "text": (
            "Restricted-party screening is performed live against the U.S. government "
            "Consolidated Screening List (CSL) via data.trade.gov. A name match returns the "
            "source list (e.g. Specially Designated Nationals), sanctions program(s) and "
            "country. Any match — or any failure to complete the check — is escalated to a "
            "human compliance officer."
        ),
    }
    return out


def _aggregate_telemetry() -> dict:
    agg: dict[str, dict] = {}
    order: list[str] = []
    for t in TELEMETRY:
        m = t["model"]
        if m not in agg:
            agg[m] = {
                "model": m,
                "role": _ROLE_BY_MODEL.get(m, ""),
                "calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cost_usd": 0.0,
            }
            order.append(m)
        a = agg[m]
        a["calls"] += 1
        a["prompt_tokens"] += t["prompt_tokens"]
        a["completion_tokens"] += t["completion_tokens"]
        a["cost_usd"] = round(a["cost_usd"] + t["cost_usd"], 6)
    return {"models": [agg[m] for m in order], "total": telemetry_summary()}


class RunRequest(BaseModel):
    id: Optional[str] = None
    text: Optional[str] = None
    profile: Optional[dict] = None  # structured intake — a ready-made ProductProfile (no planner)


def _resolve_text(req: RunRequest) -> str:
    if req.text and req.text.strip():
        return req.text.strip()
    if req.id:
        for p in _load_demo():
            if p["id"] == req.id:
                return p["query"]
        raise ValueError(f"unknown demo id {req.id!r}")
    raise ValueError("provide either 'id' or 'text'")


def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj)}\n\n"


@app.post("/run")
def run(req: RunRequest) -> StreamingResponse:
    reset_telemetry()  # per-run telemetry
    # Structured intake supplies a ready-made profile (planner skipped); else parse text.
    prof = ProductProfile(**req.profile) if req.profile else None
    free_text = None if prof is not None else _resolve_text(req)
    start_label = free_text if free_text is not None else f"[structured] {prof.description}"

    q: "queue.Queue[dict]" = queue.Queue()

    def emit(ev) -> None:
        q.put({"type": "audit", "event": ev.model_dump()})

    def worker() -> None:
        try:
            pkg = orchestrator.run(free_text=free_text, emit=emit, profile=prof)
            q.put({"type": "package", "package": pkg.model_dump()})
        except Exception as e:  # noqa: BLE001 — surface to the client, don't crash the stream
            q.put({"type": "error", "message": f"{type(e).__name__}: {e}"})
        finally:
            q.put({"type": "__done__"})

    def gen():
        threading.Thread(target=worker, daemon=True).start()
        yield _sse({"type": "start", "text": start_label})
        while True:
            item = q.get()
            if item.get("type") == "__done__":
                yield _sse({"type": "telemetry", **_aggregate_telemetry()})
                yield _sse({"type": "done"})
                break
            yield _sse(item)
            if item.get("type") == "audit":
                # push a telemetry snapshot so the cost counter climbs as models run
                yield _sse({"type": "telemetry", **_aggregate_telemetry()})
                time.sleep(_FRAME_DELAY)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


# --------------------------------------------------------------------------- #
# Feasibility Matrix endpoints (new + isolated). These do NOT touch /run or the
# orchestrator; they reuse the existing planner and the pure matrix_solver engine.
# --------------------------------------------------------------------------- #
@app.post("/feasibility")
def feasibility(req: RunRequest) -> dict:
    """{profile} -> solve the matrix directly (no LLM); or {id}|{text} -> planner -> solve."""
    reset_telemetry()
    # Structured intake: build the profile directly and solve — fully deterministic, no LLM.
    if req.profile:
        profile: ProductProfile = ProductProfile(**req.profile)
        return {
            "profile": profile.model_dump(),
            "matrix": matrix_solver.solve_matrix(profile),
            "telemetry": _aggregate_telemetry(),  # empty — no model calls
        }
    free_text = _resolve_text(req)
    planned = planner.plan(free_text)
    if isinstance(planned, NeedsInput):
        return {"needs_input": planned.model_dump(), "telemetry": _aggregate_telemetry()}
    profile = planned
    return {
        "profile": profile.model_dump(),
        "matrix": matrix_solver.solve_matrix(profile),
        "telemetry": _aggregate_telemetry(),
    }


class WhatIfRequest(BaseModel):
    profile: dict
    soc_pct: float


@app.post("/feasibility/whatif")
def feasibility_whatif(req: WhatIfRequest) -> dict:
    """Re-solve the matrix with an overridden SOC. ENGINE-ONLY (no LLM), returns <500ms."""
    profile = ProductProfile(**req.profile)
    profile.battery.soc_pct = req.soc_pct
    return {"matrix": matrix_solver.solve_matrix(profile)}


# --------------------------------------------------------------------------- #
# MSDS ingestion (new + isolated). PDF -> text (pypdf) -> reuse the planner model
# to extract the battery block. Fully guarded: a bad PDF returns {error}, never crashes.
# --------------------------------------------------------------------------- #
_MSDS_SYSTEM = """You extract the lithium-battery specification from a battery spec sheet,
MSDS, or safety datasheet. Given the document text, return a SINGLE JSON object:
{
  "chemistry": string | null,   // e.g. "li-ion", "li-po", "li-metal", "lifepo4"
  "wh": number | null,          // watt-hours PER CELL
  "cells": integer | null,      // number of cells
  "config": "installed_in_equipment" | "standalone_cells" | null,
  "un38_3": boolean | null      // true if a UN 38.3 test summary is present/passed,
                                // false if explicitly failed/absent, null if not mentioned
}

RULES:
- Use ONLY values stated in the document. If a field is not present, use null. Never guess.
- "wh" is per single cell. If only a total pack Wh and cell count are given, divide.
- "config": "installed_in_equipment" if the battery is installed in / contained in equipment;
  "standalone_cells" if shipped as loose/standalone cells; otherwise null.
- Output ONLY the JSON object, no prose.
"""


@app.post("/ingest-msds")
async def ingest_msds(file: UploadFile = File(...)) -> dict:
    # 1) read + extract text (pypdf) — guarded
    try:
        data = await file.read()
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    except Exception as e:  # noqa: BLE001 — bad PDF must return cleanly
        return {"error": f"Could not read PDF: {type(e).__name__}: {e}"}

    if not text:
        return {"error": "No extractable text found (is this a scanned / image-only PDF?)"}

    # 2) reuse the planner model to extract the battery block — guarded
    try:
        raw = chat(
            PLANNER_MODEL,
            [
                {"role": "system", "content": _MSDS_SYSTEM},
                {"role": "user", "content": text[:12000]},
            ],
            json_mode=True,
        )
        parsed = parse_json(raw)
    except Exception as e:  # noqa: BLE001
        return {"error": f"Extraction failed: {type(e).__name__}: {e}", "raw_excerpt": text[:1500]}

    extracted = {
        "chemistry": parsed.get("chemistry"),
        "wh": parsed.get("wh"),
        "cells": parsed.get("cells"),
        "config": parsed.get("config"),
        "un38_3": parsed.get("un38_3"),
    }
    return {"extracted": extracted, "raw_excerpt": text[:1500]}


# --------------------------------------------------------------------------- #
# Per-user compliance-check persistence (new + isolated). Every completed run is
# saved, owned by the authenticated Clerk user; the dashboard/history read it back.
# Auth is verified server-side (auth.resolve_user_id); the client's claimed identity
# is never trusted — only the `sub` from the verified session token.
# --------------------------------------------------------------------------- #
def current_user(
    authorization: Optional[str] = Header(None),
    x_dev_user: Optional[str] = Header(None, alias="X-Dev-User"),
) -> str:
    try:
        return auth.resolve_user_id(authorization, x_dev_user)
    except auth.AuthError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


class SaveCheckRequest(BaseModel):
    package: dict


def _landed_cost(pkg: dict) -> Optional[float]:
    """Landed total = value + duty + VAT (same formula the verdict card renders)."""
    prof = pkg.get("profile") or {}
    duty = pkg.get("duty") or {}
    val = prof.get("value_usd")
    if val is None or not duty:
        return None
    duty_amt = val * (duty.get("duty_pct") or 0) / 100
    vat_amt = (val + duty_amt) * (duty.get("vat_pct") or 0) / 100
    return round(val + duty_amt + vat_amt, 2)


@app.post("/checks")
def save_check(req: SaveCheckRequest, user_id: str = Depends(current_user)) -> dict:
    """Persist a completed compliance check for the current user. Scalars are derived
    server-side from the package (the client cannot mislabel a saved verdict)."""
    pkg = req.package or {}
    prof = pkg.get("profile") or {}
    verdict = (pkg.get("verdict") or {}).get("verdict")
    if not verdict:
        # needs_input / incomplete runs have no final verdict — nothing to persist.
        raise HTTPException(status_code=400, detail="package has no final verdict to save")
    classification = pkg.get("classification") or {}
    try:
        new_id = checks_db.insert_check(
            user_id=user_id,
            product_desc=prof.get("description"),
            origin=prof.get("origin"),
            destination=prof.get("destination"),
            transport_mode=prof.get("transport_mode"),
            consignee=prof.get("consignee"),
            verdict=verdict,
            fired_rule=(pkg.get("verdict") or {}).get("fired_rule"),
            hts_code=classification.get("code"),
            landed_cost=_landed_cost(pkg),
            result=pkg,
        )
    except checks_db.DbUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"could not save check: {type(e).__name__}")
    return {"id": new_id}


@app.get("/checks")
def get_checks(
    user_id: str = Depends(current_user),
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    verdict: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    country: Optional[str] = Query(None),
    mode: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    sort: str = Query("date"),
    order: str = Query("desc"),
) -> dict:
    """List the current user's checks with optional server-side filtering + sorting,
    paginated. All filters combine and stay owner-scoped (see checks_db.list_checks)."""
    try:
        return checks_db.list_checks(
            user_id,
            limit=limit,
            offset=offset,
            verdict=verdict,
            search=search,
            country=country,
            mode=mode,
            date_from=date_from,
            date_to=date_to,
            sort=sort,
            order=order,
        )
    except checks_db.DbUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/checks/{check_id}")
def get_check(check_id: int, user_id: str = Depends(current_user)) -> dict:
    """One check's full detail — owner-scoped. 404 if unknown, 403 if not the owner."""
    try:
        res = checks_db.get_check(user_id, check_id)
    except checks_db.DbUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    if res["status"] == "not_found":
        raise HTTPException(status_code=404, detail="check not found")
    if res["status"] == "forbidden":
        raise HTTPException(status_code=403, detail="not your check")
    return res["check"]


# --------------------------------------------------------------------------- #
# Tamper-evident audit chain (new + isolated). Verifies the hash chain of the most
# recent run. Never mutates the real chain.
# --------------------------------------------------------------------------- #
@app.get("/audit-verify")
def audit_verify() -> dict:
    """Recompute + check the hash chain of the most recent run."""
    entries = audit_chain.last_entries()
    result = audit_chain.verify_chain(entries)
    return {**result, "entries": len(entries)}


@app.get("/audit-tamper-demo")
def audit_tamper_demo() -> dict:
    """Take a COPY of the chain, alter one middle entry's event, and re-verify the copy to
    show the chain reports invalid + the broken seq. The real chain is never touched."""
    import copy

    entries = copy.deepcopy(audit_chain.last_entries())
    if not entries:
        return {"valid": True, "broken_at": None, "entries": 0, "tampered_seq": None, "note": "run a check first"}
    mid = len(entries) // 2
    entries[mid]["event"] = {**entries[mid]["event"], "event": "TAMPERED — verdict silently changed"}
    result = audit_chain.verify_chain(entries)
    return {**result, "entries": len(entries), "tampered_seq": entries[mid]["seq"]}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
