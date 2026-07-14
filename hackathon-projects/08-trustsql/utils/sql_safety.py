"""SQL safety checks — SELECT only."""

from __future__ import annotations

import re

FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|ATTACH|COPY|PUT|CALL|EXEC)\b",
    re.IGNORECASE,
)


def is_safe_select(sql: str) -> tuple[bool, str]:
    stripped = sql.strip().rstrip(";")
    if not stripped:
        return False, "Empty SQL"
    if FORBIDDEN.search(stripped):
        return False, "Only SELECT / WITH queries are allowed"
    upper = stripped.upper()
    if not (upper.startswith("SELECT") or upper.startswith("WITH")):
        return False, "Query must start with SELECT or WITH"
    return True, ""
