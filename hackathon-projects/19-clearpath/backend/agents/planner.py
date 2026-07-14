"""Planner agent (Llama-3.3-70B): free text -> ProductProfile JSON.

If a REQUIRED field is missing, returns NeedsInput{needs_input, question}.
NEVER guesses a required value.
"""
from __future__ import annotations

from typing import Union

from models import BatteryProfile, NeedsInput, ProductProfile
from nebius_client import PLANNER_MODEL, chat, parse_json

REQUIRED_FIELDS_DOC = (
    "battery config, battery chemistry, battery wh_total, battery cells, battery soc_pct, "
    "transport_mode, origin, destination, value_usd, consignee"
)

SYSTEM = f"""You are the intake PLANNER for a trade-compliance pipeline.
Convert the user's free-text shipment description into a strict JSON ProductProfile.

You MUST return a single JSON object matching EXACTLY one of these two shapes.

SHAPE A — complete profile:
{{
  "description": string,
  "battery": {{
    "present": boolean,
    "config": "installed_in_equipment" | "standalone_cells" | null,
    "chemistry": string | null,          // e.g. "li-ion", "li-po", "li-metal"
    "wh_total": number | null,           // total watt-hours
    "cells": integer | null,
    "soc_pct": number | null             // state of charge, 0-100
  }},
  "transport_mode": string,              // e.g. "air", "ocean", "road"
  "origin": string,                      // country/territory code, e.g. "CN", "HK"
  "destination": string,                 // e.g. "DE"
  "value_usd": number,
  "consignee": string
}}

SHAPE B — missing required info:
{{ "needs_input": true, "question": string }}

RULES:
- If a battery IS present, then config, chemistry, wh_total, cells, and soc_pct are ALL required.
- transport_mode, origin, destination, value_usd, consignee are ALWAYS required.
- If ANY required field is missing or unclear, return SHAPE B and ask ONE concise question.
- NEVER invent or guess a required value. Do not hallucinate battery specs.
- Required fields for reference: {REQUIRED_FIELDS_DOC}.
- Output ONLY the JSON object, no prose.
"""


def plan(free_text: str) -> Union[ProductProfile, NeedsInput]:
    raw = chat(
        PLANNER_MODEL,
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": free_text},
        ],
        json_mode=True,
    )
    data = parse_json(raw)

    if data.get("needs_input"):
        return NeedsInput(**data)

    # Validate as a full profile. If the model omitted a required field, pydantic
    # raises — we surface that as NeedsInput rather than guessing.
    try:
        profile = ProductProfile(**data)
    except Exception as exc:  # noqa: BLE001 — convert validation error to a question
        return NeedsInput(
            needs_input=True,
            question=(
                "Some required shipment details are missing or malformed; please "
                f"provide them. (parser detail: {exc})"
            ),
        )

    # Extra guard: if a battery is present, its required sub-fields must be filled.
    b: BatteryProfile = profile.battery
    if b.present:
        missing = [
            name
            for name, val in {
                "config": b.config,
                "chemistry": b.chemistry,
                "wh_total": b.wh_total,
                "cells": b.cells,
                "soc_pct": b.soc_pct,
            }.items()
            if val is None
        ]
        if missing:
            return NeedsInput(
                needs_input=True,
                question=(
                    "Battery is present but these required battery fields are missing: "
                    f"{', '.join(missing)}. Please provide them."
                ),
            )
    return profile
