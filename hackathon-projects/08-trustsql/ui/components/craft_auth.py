"""CRAFT OAuth sign-in UI for Streamlit."""

from __future__ import annotations

import os

import streamlit as st

from tools.mcp.craft_oauth import (
    PKCE_KEY,
    REDIRECT_URI_KEY,
    SESSION_KEY,
    STATE_KEY,
    build_authorization_url,
    clear_tokens,
    default_redirect_uri,
    exchange_code_for_tokens,
    forget_oauth_flow,
    get_access_token_from_session,
    recall_oauth_flow,
    remember_oauth_flow,
    store_tokens,
)


def handle_oauth_callback() -> bool:
    """Process ?code=&state= redirect from Keycloak. Returns True if handled."""
    params = st.query_params
    code = params.get("code")
    state = params.get("state")
    if not code or not state:
        return False

    expected_state = st.session_state.get(STATE_KEY)
    verifier = st.session_state.get(PKCE_KEY)
    redirect_uri = st.session_state.get(REDIRECT_URI_KEY)

    recalled = recall_oauth_flow(state)
    if recalled:
        verifier, redirect_uri = recalled
    elif not redirect_uri:
        redirect_uri = default_redirect_uri()

    if expected_state and state != expected_state:
        st.sidebar.error("OAuth state mismatch — click Sign in with CRAFT again.")
        return True
    if not verifier:
        st.sidebar.error("OAuth session expired — click Sign in with CRAFT again.")
        return True

    try:
        tokens = exchange_code_for_tokens(code, verifier, redirect_uri=redirect_uri)
        store_tokens(st.session_state, tokens)
        forget_oauth_flow(state)
        st.session_state.pop(PKCE_KEY, None)
        st.session_state.pop(STATE_KEY, None)
        st.query_params.clear()
        st.sidebar.success("Signed in to CRAFT")
        return True
    except Exception as exc:
        st.sidebar.error(f"CRAFT sign-in failed: {exc}")
        return True


def render_craft_auth() -> str | None:
    """Render CRAFT auth controls. Returns current bearer token if available."""
    handle_oauth_callback()

    token = get_access_token_from_session(st.session_state)
    signed_in = bool(st.session_state.get(SESSION_KEY))

    if signed_in and token:
        st.success("Signed in to CRAFT (OAuth)")
        if st.button("Sign out of CRAFT", use_container_width=True, key="craft_sign_out"):
            clear_tokens(st.session_state)
            st.rerun()
        return token

    st.caption(
        "Open this app at **http://127.0.0.1:8501** (not localhost). "
        "CRAFT OAuth only accepts the 127.0.0.1 callback."
    )
    st.caption(f"OAuth callback: `{default_redirect_uri()}`")

    if st.button("Sign in with CRAFT", type="primary", use_container_width=True, key="craft_sign_in"):
        try:
            redirect_uri = default_redirect_uri()
            auth_url, oauth_state, verifier = build_authorization_url(redirect_uri=redirect_uri)
            st.session_state[STATE_KEY] = oauth_state
            st.session_state[PKCE_KEY] = verifier
            st.session_state[REDIRECT_URI_KEY] = redirect_uri
            remember_oauth_flow(oauth_state, verifier, redirect_uri)
            st.markdown(
                f'<meta http-equiv="refresh" content="0;url={auth_url}">',
                unsafe_allow_html=True,
            )
            st.link_button("Open CRAFT login", auth_url, use_container_width=True)
        except Exception as exc:
            st.error(f"Could not start CRAFT sign-in: {exc}")

    with st.expander("Advanced: paste access token"):
        manual = st.text_input(
            "CRAFT Access Token",
            type="password",
            value=os.getenv("CRAFT_ACCESS_TOKEN", ""),
            help="Optional — only if OAuth sign-in is unavailable",
            key="craft_manual_token",
        )
        if manual:
            os.environ["CRAFT_ACCESS_TOKEN_SESSION"] = manual
            os.environ["CRAFT_ACCESS_TOKEN"] = manual
            return manual

    return token
