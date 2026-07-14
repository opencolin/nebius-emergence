"""Per-user store of completed compliance checks -> Neon Postgres.

Unlike `decisions_db` (a write-only, append-only audit log), this table is READ BACK
to render a user's dashboard and history. Every row is owned by a Clerk `user_id` and
all reads are scoped to that owner, so one user can never see another's checks.

It stores the scalar fields needed to render a list/stat row PLUS the full result
package (jsonb) so a detail view can be reconstructed without re-running the pipeline.

This module is NOT an engine and is not imported by anything under engines/. A failure
here can never alter a verdict — the verdict is already final before a check is saved.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional

import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("clearpath.checks")

_CONNECT_TIMEOUT = 10

DDL = """
CREATE TABLE IF NOT EXISTS checks (
  id serial PRIMARY KEY,
  user_id text NOT NULL,
  ts timestamptz NOT NULL DEFAULT now(),
  product_desc text,
  origin text,
  destination text,
  transport_mode text,
  consignee text,
  verdict text,
  fired_rule text,
  hts_code text,
  landed_cost numeric,
  result jsonb
);
CREATE INDEX IF NOT EXISTS checks_user_ts_idx ON checks (user_id, ts DESC);
"""

# Columns returned for list/summary rows (never the heavy `result` blob).
_SUMMARY_COLS = (
    "id, ts, product_desc, origin, destination, transport_mode, consignee, "
    "verdict, fired_rule, hts_code, landed_cost"
)


class DbUnavailable(RuntimeError):
    pass


def _dsn() -> str:
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise DbUnavailable("DATABASE_URL is not set (add the Neon pooler DSN to backend/.env)")
    return dsn


def _connect():
    return psycopg2.connect(_dsn(), connect_timeout=_CONNECT_TIMEOUT)


def create_table() -> None:
    conn = _connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(DDL)
    finally:
        conn.close()


def _to_summary(row: dict) -> dict:
    """Normalise a DB row into a JSON-friendly summary for the frontend."""
    return {
        "id": row["id"],
        "ts": row["ts"].isoformat() if row.get("ts") else None,
        "product_desc": row.get("product_desc"),
        "origin": row.get("origin"),
        "destination": row.get("destination"),
        "transport_mode": row.get("transport_mode"),
        "consignee": row.get("consignee"),
        "verdict": row.get("verdict"),
        "fired_rule": row.get("fired_rule"),
        "hts_code": row.get("hts_code"),
        "landed_cost": float(row["landed_cost"]) if row.get("landed_cost") is not None else None,
    }


def insert_check(
    *,
    user_id: str,
    product_desc: Optional[str],
    origin: Optional[str],
    destination: Optional[str],
    transport_mode: Optional[str],
    consignee: Optional[str],
    verdict: Optional[str],
    fired_rule: Optional[str],
    hts_code: Optional[str],
    landed_cost: Optional[float],
    result: dict[str, Any],
) -> int:
    """Insert one owned check and return its new id. Raises on DB failure so the
    caller (the /checks endpoint) can report it — this is a real user action, not the
    fire-and-forget audit log."""
    conn = _connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO checks (
                  user_id, product_desc, origin, destination, transport_mode, consignee,
                  verdict, fired_rule, hts_code, landed_cost, result
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING id;
                """,
                (
                    user_id, product_desc, origin, destination, transport_mode, consignee,
                    verdict, fired_rule, hts_code, landed_cost, json.dumps(result),
                ),
            )
            return int(cur.fetchone()[0])
    finally:
        conn.close()


# Sortable columns exposed to the API — a whitelist so the ORDER BY is never built
# from raw client input (SQL-injection safe). "verdict" sorts alphabetically, which
# happens to group APPROVE / BLOCK / ESCALATE_TO_HUMAN sensibly.
_SORT_COLUMNS = {"date": "ts", "verdict": "verdict"}


def list_checks(
    user_id: str,
    *,
    limit: int = 10,
    offset: int = 0,
    verdict: Optional[str] = None,
    search: Optional[str] = None,
    country: Optional[str] = None,
    mode: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    sort: str = "date",
    order: str = "desc",
) -> dict:
    """Return the user's checks with optional server-side filtering + sorting, paginated.

    Filters (all combine, all owner-scoped):
      verdict    exact match on the final verdict
      search     case-insensitive substring of product_desc OR consignee
      country    exact destination code
      mode       exact transport_mode
      date_from  ts on/after this date (YYYY-MM-DD)
      date_to    ts on/before this date, inclusive of the whole day

    Returns:
      total          grand total of ALL the user's checks (unfiltered) — header count
      filtered_total count matching the current filters — drives pagination
      stats          verdict counts across ALL the user's checks (unfiltered) — chips
      items          the filtered + sorted page
      facets         distinct destinations / modes the user has used — dropdown options
    """
    limit = max(1, min(limit, 100))
    offset = max(0, offset)

    # --- filter WHERE clause (owner scope always first) ---
    where = ["user_id = %s"]
    params: list[Any] = [user_id]
    if verdict:
        where.append("verdict = %s")
        params.append(verdict)
    if search:
        where.append("(product_desc ILIKE %s OR consignee ILIKE %s)")
        like = f"%{search}%"
        params.extend([like, like])
    if country:
        where.append("destination = %s")
        params.append(country)
    if mode:
        where.append("transport_mode = %s")
        params.append(mode)
    if date_from:
        where.append("ts >= %s::date")
        params.append(date_from)
    if date_to:
        where.append("ts < (%s::date + interval '1 day')")  # inclusive end-of-day
        params.append(date_to)
    where_sql = " AND ".join(where)

    # --- ORDER BY from the whitelist only ---
    sort_col = _SORT_COLUMNS.get(sort, "ts")
    direction = "ASC" if str(order).lower() == "asc" else "DESC"
    order_sql = f"{sort_col} {direction}, id DESC"

    conn = _connect()
    try:
        with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            # filtered, sorted page
            cur.execute(
                f"SELECT {_SUMMARY_COLS} FROM checks WHERE {where_sql} "
                f"ORDER BY {order_sql} LIMIT %s OFFSET %s;",
                (*params, limit, offset),
            )
            items = [_to_summary(r) for r in cur.fetchall()]

            # count matching the filters (for pagination)
            cur.execute(f"SELECT count(*) AS n FROM checks WHERE {where_sql};", tuple(params))
            filtered_total = int(cur.fetchone()["n"])

            # unfiltered verdict stats + grand total (owner scope only)
            cur.execute(
                "SELECT verdict, count(*) AS n FROM checks WHERE user_id = %s GROUP BY verdict;",
                (user_id,),
            )
            stats = {"APPROVE": 0, "BLOCK": 0, "ESCALATE_TO_HUMAN": 0}
            total = 0
            for r in cur.fetchall():
                n = int(r["n"])
                total += n
                if r["verdict"] in stats:
                    stats[r["verdict"]] += n

            # facets for the dropdowns (owner scope, unfiltered)
            cur.execute(
                "SELECT DISTINCT destination FROM checks WHERE user_id = %s "
                "AND destination IS NOT NULL AND destination <> '' ORDER BY destination;",
                (user_id,),
            )
            destinations = [r["destination"] for r in cur.fetchall()]
            cur.execute(
                "SELECT DISTINCT transport_mode FROM checks WHERE user_id = %s "
                "AND transport_mode IS NOT NULL AND transport_mode <> '' ORDER BY transport_mode;",
                (user_id,),
            )
            modes = [r["transport_mode"] for r in cur.fetchall()]
    finally:
        conn.close()
    return {
        "total": total,
        "filtered_total": filtered_total,
        "stats": stats,
        "items": items,
        "facets": {"destinations": destinations, "modes": modes},
    }


def get_check(user_id: str, check_id: int) -> dict:
    """Return one check's full detail, OWNER-SCOPED.

    Returns {"status": "ok", "check": {...}} when the caller owns it,
    {"status": "not_found"} when no such id exists, and
    {"status": "forbidden"} when the id exists but belongs to another user.
    """
    conn = _connect()
    try:
        with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                f"SELECT user_id, {_SUMMARY_COLS}, result FROM checks WHERE id = %s;",
                (check_id,),
            )
            row = cur.fetchone()
    finally:
        conn.close()

    if row is None:
        return {"status": "not_found"}
    if row["user_id"] != user_id:
        return {"status": "forbidden"}
    detail = _to_summary(row)
    detail["result"] = row.get("result")
    return {"status": "ok", "check": detail}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    create_table()
    print("checks table ready.")
