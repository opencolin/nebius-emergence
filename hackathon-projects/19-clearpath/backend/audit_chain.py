"""Hash-chained, tamper-evident audit log. ADDITIVE + ISOLATED.

Wraps the EXISTING audit events with a SHA-256 hash chain. It does NOT change which
events are produced, nor any verdict / matrix / screening / CRAFT logic. Pure stdlib
(hashlib / json / datetime) — no LLM, no engine imports.

Each entry = {seq, ts, event, prev_hash, hash} where
  hash = sha256(f"{seq}|{ts}|{json.dumps(event, sort_keys=True)}|{prev_hash}").hexdigest()
The genesis entry links to prev_hash = "0" * 64.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

GENESIS_PREV = "0" * 64


def _hash(seq: int, ts: str, event: Dict[str, Any], prev_hash: str) -> str:
    payload = f"{seq}|{ts}|{json.dumps(event, sort_keys=True)}|{prev_hash}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class AuditChain:
    """Append-only hash chain. Each entry is linked to the previous one by hash."""

    def __init__(self) -> None:
        self.entries: List[Dict[str, Any]] = []

    def append(self, event: Dict[str, Any]) -> Dict[str, Any]:
        seq = len(self.entries)
        prev_hash = self.entries[-1]["hash"] if self.entries else GENESIS_PREV
        ts = datetime.now(timezone.utc).isoformat()
        entry = {
            "seq": seq,
            "ts": ts,
            "event": event,
            "prev_hash": prev_hash,
            "hash": _hash(seq, ts, event, prev_hash),
        }
        self.entries.append(entry)
        return entry

    def get_chain(self) -> List[Dict[str, Any]]:
        return list(self.entries)


def verify_chain(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Recompute every hash and check every link. Returns {valid, broken_at} where
    broken_at is the first seq whose hash or prev-link does not check out (else null)."""
    prev = GENESIS_PREV
    for e in entries:
        recomputed = _hash(e["seq"], e["ts"], e["event"], e["prev_hash"])
        if e["prev_hash"] != prev or e["hash"] != recomputed:
            return {"valid": False, "broken_at": e["seq"]}
        prev = e["hash"]
    return {"valid": True, "broken_at": None}


# --------------------------------------------------------------------------- #
# Module-level pointer to the most recent run's chain (so /audit-verify and the
# tamper demo can operate on it without threading it through every caller).
# --------------------------------------------------------------------------- #
_last: Optional[AuditChain] = None


def set_last(chain: AuditChain) -> None:
    global _last
    _last = chain


def last_entries() -> List[Dict[str, Any]]:
    return _last.get_chain() if _last is not None else []
