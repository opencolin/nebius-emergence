"""Append-only audit log of compliance decisions -> Neon Postgres.

This is a WRITE-ONLY side channel. The row is recorded AFTER policy_gate has already
produced the final verdict; nothing here is ever read back into the decision path, so it
cannot change any verdict. A logging failure must NEVER break a run — every DB error is
swallowed with a warning.

NOTE: this module is imported by orchestrator.py, NOT by anything under engines/
(engines stay pure/deterministic). It is not an LLM module.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

import psycopg2
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("clearpath.decisions")

DDL = """
CREATE TABLE IF NOT EXISTS decisions (
  id serial PRIMARY KEY,
  ts timestamptz DEFAULT now(),
  product_desc text,
  origin text, destination text, transport_mode text,
  hts_code text,
  verdict text,
  fired_rule text,
  dg_un text,
  duty_pct numeric, vat_pct numeric,
  screening_hit boolean,
  matched_entity text,
  screening_source text,
  consignee text
);
"""

_INSERT = """
INSERT INTO decisions (
  product_desc, origin, destination, transport_mode, hts_code, verdict, fired_rule,
  dg_un, duty_pct, vat_pct, screening_hit, matched_entity, screening_source, consignee
) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s);
"""

_CONNECT_TIMEOUT = 10  # seconds — a hung DB must not stall a run


def _dsn() -> Optional[str]:
    return os.environ.get("DATABASE_URL")


def create_table() -> None:
    """Create the decisions table if it does not exist. Used for one-time setup."""
    dsn = _dsn()
    if not dsn:
        raise RuntimeError("DATABASE_URL is not set (add the Neon pooler DSN to backend/.env)")
    conn = psycopg2.connect(dsn, connect_timeout=_CONNECT_TIMEOUT)
    try:
        with conn, conn.cursor() as cur:
            cur.execute(DDL)
    finally:
        conn.close()


def log_decision(
    *,
    product_desc: Optional[str] = None,
    origin: Optional[str] = None,
    destination: Optional[str] = None,
    transport_mode: Optional[str] = None,
    hts_code: Optional[str] = None,
    verdict: Optional[str] = None,
    fired_rule: Optional[str] = None,
    dg_un: Optional[str] = None,
    duty_pct: Optional[float] = None,
    vat_pct: Optional[float] = None,
    screening_hit: Optional[bool] = None,
    matched_entity: Optional[str] = None,
    screening_source: Optional[str] = None,
    consignee: Optional[str] = None,
) -> None:
    """Insert one decision row. NEVER raises — a logging failure is warned and ignored
    so it can never break a run or alter a verdict."""
    dsn = _dsn()
    if not dsn:
        logger.warning("DATABASE_URL not set — skipping decision log (verdict unaffected)")
        return
    conn = None
    try:
        conn = psycopg2.connect(dsn, connect_timeout=_CONNECT_TIMEOUT)
        with conn, conn.cursor() as cur:
            cur.execute(
                _INSERT,
                (
                    product_desc, origin, destination, transport_mode, hts_code, verdict,
                    fired_rule, dg_un, duty_pct, vat_pct, screening_hit, matched_entity,
                    screening_source, consignee,
                ),
            )
    except Exception as e:  # noqa: BLE001 — logging must never break a run
        logger.warning("decision logging failed (ignored): %s", e)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    create_table()
    print("decisions table ready.")
