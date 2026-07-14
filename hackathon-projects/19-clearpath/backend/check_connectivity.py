"""STEP 0 — Nebius connectivity check. Run this FIRST; stop if it fails.

Calls each of the three configured models with a trivial "reply OK" prompt and prints
the response. If a model 404s (not found), lists the available models so you can swap.
"""
from __future__ import annotations

import sys

from nebius_client import (
    CLASSIFIER_MODEL,
    PLANNER_MODEL,
    VERIFIER_MODEL,
    chat,
    get_client,
)

MODELS = [
    ("planner", PLANNER_MODEL),
    ("classifier", CLASSIFIER_MODEL),
    ("verifier", VERIFIER_MODEL),
]


def list_available() -> None:
    try:
        models = get_client().models.list()
        print("\nAvailable models on this endpoint:")
        for m in models.data:
            print(f"  - {m.id}")
    except Exception as exc:  # noqa: BLE001
        print(f"  (could not list models: {exc})")


def main() -> int:
    ok = True
    for role, model in MODELS:
        try:
            reply = chat(
                model,
                [{"role": "user", "content": "Reply with exactly: OK"}],
                max_tokens=16,
            )
            print(f"[OK]   {role:10s} {model} -> {reply.strip()!r}")
        except Exception as exc:  # noqa: BLE001
            ok = False
            print(f"[FAIL] {role:10s} {model} -> {type(exc).__name__}: {exc}")
            if "404" in str(exc) or "not found" in str(exc).lower():
                list_available()
    if not ok:
        print("\nConnectivity check FAILED. Fix model IDs / key before continuing.")
        return 1
    print("\nAll three models reachable. Connectivity OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
