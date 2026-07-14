"""Nebius reasoning client — a thin OpenAI-SDK wrapper with per-call telemetry.

Every call records {model, prompt_tokens, completion_tokens, latency_ms, cost_usd}
into an in-memory TELEMETRY list (surfaced in the UI in a later task).

This module (and anything under agents/) is the ONLY place LLM code lives.
engines/ must NEVER import this module. See CLAUDE.md HARD INVARIANT.
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()  # picks up backend/.env

NEBIUS_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"

# The three model families used on purpose (one per agent).
PLANNER_MODEL = "meta-llama/Llama-3.3-70B-Instruct"
# NOTE: Qwen2.5-72B / DeepSeek-V3 (per spec) 404 on this Nebius endpoint; swapped to the
# closest same-family models actually available (checked via client.models.list()).
CLASSIFIER_MODEL = "Qwen/Qwen3-235B-A22B-Instruct-2507"
VERIFIER_MODEL = "deepseek-ai/DeepSeek-V4-Pro"

# Approximate Nebius Token Factory prices, USD per 1M tokens (input, output).
# Estimates only — used for telemetry/cost surfacing, not billing.
_PRICE_PER_1M: Dict[str, tuple] = {
    PLANNER_MODEL: (0.13, 0.40),
    CLASSIFIER_MODEL: (0.13, 0.40),
    VERIFIER_MODEL: (0.50, 1.50),
}
_DEFAULT_PRICE = (0.20, 0.60)

# In-memory telemetry (module-level singleton).
TELEMETRY: List[Dict[str, Any]] = []

_client: Optional[OpenAI] = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        api_key = os.environ.get("NEBIUS_API_KEY")
        if not api_key:
            raise RuntimeError(
                "NEBIUS_API_KEY is not set. Add it to backend/.env before running."
            )
        _client = OpenAI(base_url=NEBIUS_BASE_URL, api_key=api_key)
    return _client


def _cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    in_price, out_price = _PRICE_PER_1M.get(model, _DEFAULT_PRICE)
    return round(
        (prompt_tokens / 1_000_000) * in_price
        + (completion_tokens / 1_000_000) * out_price,
        6,
    )


def chat(
    model: str,
    messages: List[Dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float = 0.0,
    max_tokens: int = 1500,
) -> str:
    """Single chat completion. Records telemetry. Returns the raw text content."""
    client = get_client()
    kwargs: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    t0 = time.perf_counter()
    resp = client.chat.completions.create(**kwargs)
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    usage = resp.usage
    prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
    completion_tokens = getattr(usage, "completion_tokens", 0) or 0

    TELEMETRY.append(
        {
            "model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "latency_ms": latency_ms,
            "cost_usd": _cost_usd(model, prompt_tokens, completion_tokens),
        }
    )
    return resp.choices[0].message.content or ""


def parse_json(raw: str) -> Dict[str, Any]:
    """Robustly parse a model's JSON reply: tolerate ```json fences and any
    leading/trailing prose by extracting the outermost {...} object."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def telemetry_summary() -> Dict[str, Any]:
    total_cost = round(sum(t["cost_usd"] for t in TELEMETRY), 6)
    total_prompt = sum(t["prompt_tokens"] for t in TELEMETRY)
    total_completion = sum(t["completion_tokens"] for t in TELEMETRY)
    return {
        "calls": len(TELEMETRY),
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_cost_usd": total_cost,
    }


def reset_telemetry() -> None:
    TELEMETRY.clear()
