"""CRAFT MCP OAuth 2.0 PKCE — same flow Cursor uses, for standalone Streamlit."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx

from tools.mcp.config import load_craft_mcp_config

logger = logging.getLogger(__name__)

SESSION_KEY = "craft_oauth_tokens"
PKCE_KEY = "craft_oauth_pkce"
STATE_KEY = "craft_oauth_state"
REDIRECT_URI_KEY = "craft_oauth_redirect_uri"
DEFAULT_SCOPES = "openid profile email organization"
_PKCE_CACHE = Path.home() / ".trustsql_craft_oauth.json"
_PKCE_TTL_SECONDS = 600


def _load_pkce_cache() -> dict[str, Any]:
    if not _PKCE_CACHE.exists():
        return {}
    try:
        return json.loads(_PKCE_CACHE.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def _save_pkce_cache(data: dict[str, Any]) -> None:
    try:
        _PKCE_CACHE.write_text(json.dumps(data))
    except OSError as exc:
        logger.warning("Could not persist OAuth PKCE cache: %s", exc)


def remember_oauth_flow(state: str, verifier: str, redirect_uri: str) -> None:
    """Persist PKCE across redirect (localhost vs 127.0.0.1 breaks Streamlit cookies)."""
    now = time.time()
    cache = {
        key: value
        for key, value in _load_pkce_cache().items()
        if now - float(value.get("ts", 0)) < _PKCE_TTL_SECONDS
    }
    cache[state] = {"verifier": verifier, "redirect_uri": redirect_uri, "ts": now}
    _save_pkce_cache(cache)


def recall_oauth_flow(state: str) -> tuple[str, str] | None:
    entry = _load_pkce_cache().get(state)
    if not entry:
        return None
    if time.time() - float(entry.get("ts", 0)) > _PKCE_TTL_SECONDS:
        return None
    verifier = entry.get("verifier")
    redirect_uri = entry.get("redirect_uri")
    if verifier and redirect_uri:
        return verifier, redirect_uri
    return None


def forget_oauth_flow(state: str) -> None:
    cache = _load_pkce_cache()
    if state in cache:
        del cache[state]
        _save_pkce_cache(cache)


@dataclass
class OAuthEndpoints:
    authorization_endpoint: str
    token_endpoint: str
    registration_endpoint: str | None = None


@dataclass
class TokenSet:
    access_token: str
    refresh_token: str | None = None
    expires_at: float = 0.0

    @property
    def is_expired(self) -> bool:
        if not self.expires_at:
            return False
        return time.time() >= self.expires_at - 30

    def to_dict(self) -> dict[str, Any]:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TokenSet:
        return cls(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token"),
            expires_at=float(data.get("expires_at", 0)),
        )


def _mcp_origin(mcp_url: str) -> str:
    parsed = urlparse(mcp_url)
    return f"{parsed.scheme}://{parsed.netloc}"


def discover_oauth_endpoints(mcp_url: str | None = None) -> OAuthEndpoints:
    cfg = load_craft_mcp_config()
    url = mcp_url or cfg.url
    origin = _mcp_origin(url)
    metadata_url = f"{origin}/.well-known/oauth-protected-resource/mcp"

    with httpx.Client(timeout=20.0) as client:
        prm = client.get(metadata_url).json()
        auth_servers = prm.get("authorization_servers") or []
        if not auth_servers:
            raise RuntimeError(f"No authorization server in {metadata_url}")
        issuer = auth_servers[0].rstrip("/")
        oidc = client.get(f"{issuer}/.well-known/openid-configuration").json()

    return OAuthEndpoints(
        authorization_endpoint=oidc["authorization_endpoint"],
        token_endpoint=oidc["token_endpoint"],
        registration_endpoint=oidc.get("registration_endpoint"),
    )


def generate_pkce() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def default_redirect_uri() -> str:
    """CRAFT Keycloak allows 127.0.0.1 loopback, not localhost."""
    port = os.getenv("STREAMLIT_SERVER_PORT", "8501")
    return f"http://127.0.0.1:{port}/"


def build_authorization_url(
    *,
    redirect_uri: str | None = None,
    client_id: str | None = None,
    state: str | None = None,
    code_challenge: str | None = None,
    scopes: str = DEFAULT_SCOPES,
) -> tuple[str, str, str]:
    """Return (authorization_url, state, code_verifier)."""
    cfg = load_craft_mcp_config()
    endpoints = discover_oauth_endpoints(cfg.url)
    verifier, challenge = generate_pkce() if code_challenge is None else ("", code_challenge)
    if not code_challenge:
        code_challenge = challenge
    else:
        verifier = secrets.token_urlsafe(32)

    oauth_state = state or secrets.token_urlsafe(16)
    redirect = redirect_uri or default_redirect_uri()
    cid = client_id or cfg.client_id

    params = {
        "response_type": "code",
        "client_id": cid,
        "redirect_uri": redirect,
        "scope": scopes,
        "state": oauth_state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    url = f"{endpoints.authorization_endpoint}?{urlencode(params)}"
    return url, oauth_state, verifier


def exchange_code_for_tokens(
    code: str,
    code_verifier: str,
    *,
    redirect_uri: str | None = None,
    client_id: str | None = None,
) -> TokenSet:
    cfg = load_craft_mcp_config()
    endpoints = discover_oauth_endpoints(cfg.url)
    redirect = redirect_uri or default_redirect_uri()
    cid = client_id or cfg.client_id

    data = {
        "grant_type": "authorization_code",
        "client_id": cid,
        "code": code,
        "redirect_uri": redirect,
        "code_verifier": code_verifier,
    }
    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            endpoints.token_endpoint,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if response.status_code >= 400:
            raise RuntimeError(f"Token exchange failed ({response.status_code}): {response.text[:300]}")
        payload = response.json()

    expires_in = int(payload.get("expires_in", 300))
    return TokenSet(
        access_token=payload["access_token"],
        refresh_token=payload.get("refresh_token"),
        expires_at=time.time() + expires_in,
    )


def refresh_access_token(refresh_token: str, *, client_id: str | None = None) -> TokenSet:
    cfg = load_craft_mcp_config()
    endpoints = discover_oauth_endpoints(cfg.url)
    cid = client_id or cfg.client_id

    data = {
        "grant_type": "refresh_token",
        "client_id": cid,
        "refresh_token": refresh_token,
    }
    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            endpoints.token_endpoint,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response.raise_for_status()
        payload = response.json()

    expires_in = int(payload.get("expires_in", 300))
    return TokenSet(
        access_token=payload["access_token"],
        refresh_token=payload.get("refresh_token", refresh_token),
        expires_at=time.time() + expires_in,
    )


def get_access_token_from_session(session_state: Any) -> str | None:
    """Read CRAFT bearer token from Streamlit session (OAuth or manual)."""
    manual = os.getenv("CRAFT_ACCESS_TOKEN") or os.getenv("CRAFT_ACCESS_TOKEN_SESSION")
    if manual:
        return manual

    raw = session_state.get(SESSION_KEY)
    if not raw:
        return None

    tokens = TokenSet.from_dict(raw)
    if tokens.is_expired and tokens.refresh_token:
        try:
            tokens = refresh_access_token(tokens.refresh_token)
            session_state[SESSION_KEY] = tokens.to_dict()
        except Exception as exc:
            logger.warning("CRAFT token refresh failed: %s", exc)
            session_state.pop(SESSION_KEY, None)
            return None

    os.environ["CRAFT_ACCESS_TOKEN_SESSION"] = tokens.access_token
    return tokens.access_token


def store_tokens(session_state: Any, tokens: TokenSet) -> None:
    session_state[SESSION_KEY] = tokens.to_dict()
    os.environ["CRAFT_ACCESS_TOKEN_SESSION"] = tokens.access_token


def clear_tokens(session_state: Any) -> None:
    session_state.pop(SESSION_KEY, None)
    session_state.pop(PKCE_KEY, None)
    session_state.pop(STATE_KEY, None)
    session_state.pop(REDIRECT_URI_KEY, None)
    os.environ.pop("CRAFT_ACCESS_TOKEN_SESSION", None)
