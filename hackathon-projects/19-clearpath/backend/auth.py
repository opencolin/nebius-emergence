"""Server-side Clerk session verification for the ClearPath API.

Reads/writes of a user's compliance checks must be scoped to the *authenticated*
Clerk user. The frontend sends the Clerk session JWT as `Authorization: Bearer <jwt>`;
we verify its RS256 signature against the instance's JWKS and trust ONLY the `sub`
claim from the verified token — never a user id claimed by the client body/query.

Dev-mode fallback: if no Clerk issuer is configured (the app's existing "no keys"
mode), we accept an `X-Dev-User` header (default "dev-user") so the app stays runnable
without accounts, exactly like the rest of the stack.

This module is NOT an engine and is not imported by anything under engines/.
"""
from __future__ import annotations

import base64
import functools
import logging
import os
from typing import Optional

import jwt
from jwt import PyJWKClient

logger = logging.getLogger("clearpath.auth")

_DEV_USER_DEFAULT = "dev-user"


class AuthError(Exception):
    """Raised when a request that requires a real Clerk user cannot be verified."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _issuer() -> Optional[str]:
    """Resolve the Clerk token issuer, e.g. https://<slug>.clerk.accounts.dev.

    Prefer an explicit CLERK_JWT_ISSUER; otherwise derive it from the publishable
    key, which base64-encodes "<frontend-api-host>$".
    """
    explicit = os.environ.get("CLERK_JWT_ISSUER")
    if explicit:
        return explicit.rstrip("/")

    pk = os.environ.get("CLERK_PUBLISHABLE_KEY") or os.environ.get(
        "NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY"
    )
    if not pk:
        return None
    try:
        b64 = pk.split("_", 2)[-1]  # strip pk_test_ / pk_live_
        b64 += "=" * (-len(b64) % 4)  # pad
        host = base64.b64decode(b64).decode().rstrip("$")
        return f"https://{host}" if host else None
    except Exception as e:  # noqa: BLE001 — bad key -> treat as unconfigured (dev mode)
        logger.warning("could not derive Clerk issuer from publishable key: %s", e)
        return None


def clerk_configured() -> bool:
    return _issuer() is not None


@functools.lru_cache(maxsize=1)
def _jwks_client() -> PyJWKClient:
    iss = _issuer()
    assert iss is not None  # guarded by callers
    return PyJWKClient(f"{iss}/.well-known/jwks.json")


def _verify_bearer(token: str) -> str:
    """Verify a Clerk session JWT and return its `sub` (the Clerk user id)."""
    iss = _issuer()
    try:
        signing_key = _jwks_client().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=iss,
            options={"verify_aud": False},  # Clerk session tokens carry no fixed aud
            leeway=30,  # tolerate minor clock skew
        )
    except Exception as e:  # noqa: BLE001
        raise AuthError(401, f"invalid session token: {type(e).__name__}") from e
    sub = claims.get("sub")
    if not sub:
        raise AuthError(401, "session token missing subject")
    return sub


def resolve_user_id(
    authorization: Optional[str],
    x_dev_user: Optional[str] = None,
) -> str:
    """Return the authoritative user id for this request.

    - Clerk configured  -> require a valid Bearer token; return its verified `sub`.
    - Clerk not configured (dev mode) -> use X-Dev-User, defaulting to "dev-user".
    """
    if not clerk_configured():
        return (x_dev_user or _DEV_USER_DEFAULT).strip() or _DEV_USER_DEFAULT

    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthError(401, "missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise AuthError(401, "empty bearer token")
    return _verify_bearer(token)
