"""Streamlit UI for the Dependency Risk Auditor (standalone / Streamlit Cloud build).

Describe the audit scope. A Google ADK agent (Nebius Token Factory model, via MCPToolset
connected straight to Craft) orchestrates the whole thing itself — discovering both
connections' schemas, finding manifests, extracting dependencies, checking them against
deps.dev, and writing the report — and you watch it reason live. Run with:
    streamlit run app.py
"""
import json
import os
from pathlib import Path

import streamlit as st


def _bootstrap_secrets() -> None:
    """Move Streamlit secrets into the environment / token cache BEFORE the app modules load.

    Two reasons this has to run first:
    * ``config`` reads ``NEBIUS_API_KEY`` / ``NEBIUS_MODEL`` at import time, so the env vars
      must exist before ``import config`` below.
    * Craft's OAuth is an interactive browser + localhost-callback flow that cannot run on a
      headless host (Streamlit Cloud). Instead we seed ``.token_cache.json`` from a secret you
      generated locally; the OAuth provider then reuses that token and silently refreshes it
      via the refresh_token grant — no browser needed. If the refresh token itself expires,
      re-run OAuth locally and update the secret.
    """
    try:
        secrets = dict(st.secrets)  # raises if no secrets configured (fine locally)
    except Exception:
        secrets = {}

    for key in ("NEBIUS_API_KEY", "NEBIUS_MODEL", "DRA_MAX_REPOS"):
        val = secrets.get(key)
        if val and not os.environ.get(key):
            os.environ[key] = str(val)

    raw = secrets.get("CRAFT_TOKEN_CACHE") or os.environ.get("CRAFT_TOKEN_CACHE")
    if raw:
        cache = Path(__file__).parent / ".token_cache.json"
        # Only seed if absent, so tokens the OAuth provider refreshes and writes back during
        # this session aren't clobbered by the (now-stale) original secret on every rerun.
        if not cache.exists():
            cache.write_text(raw if isinstance(raw, str) else json.dumps(raw))


_bootstrap_secrets()

from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamablehttp_client

import config
from agent import run
from config import DEFAULT_QUESTION
from craft_auth import build_oauth_provider

import asyncio

EXAMPLE_QUESTIONS = [
    DEFAULT_QUESTION,
    "Check every package.json found at a root or shallow path against deps.dev and report "
    "any repo with a known-vulnerable NPM dependency.",
    "Find all pom.xml files, extract their Maven dependencies, and flag any with published "
    "advisories.",
    "How many of the manifest files in the sample even resolve to a package deps.dev has "
    "data for? Report the checkable vs. unchecked ratio.",
]

st.set_page_config(page_title="Dependency Risk Auditor", page_icon="🛡️", layout="wide")
st.title("🛡️ Dependency Risk Auditor")
st.caption(
    f"A Google ADK agent audits **{config.MAX_REPOS} repositories** in depth — for each it "
    "extracts every declared dependency and checks it against deps.dev's advisory data, "
    "reporting vulnerable / clean / unchecked packages with charts. It writes read-only SQL "
    "from a pre-seeded schema and runs it through Craft's `execute_query` (the fast path — "
    "Craft's slow `generate_sql` is bypassed). Model: Nebius Token Factory "
    f"(`{config.NEBIUS_MODEL}`). Watch it reason live below."
)
if not config.NEBIUS_API_KEY:
    st.warning("NEBIUS_API_KEY is not set — set it before running an audit.")


async def _check_connection() -> str:
    auth = await build_oauth_provider()
    async with streamablehttp_client(config.MCP_URL, auth=auth, headers=config.HEADERS) as (r, w, _):
        async with ClientSession(r, w) as session:
            await session.initialize()
            result = await session.call_tool("hello_world", {})
            return result.content[0].text


with st.sidebar:
    st.header("Connection")
    st.write("Complete OAuth once before running (opens a browser tab).")
    if st.button("Check connection"):
        with st.spinner("Contacting em-runtime…"):
            try:
                st.success(f"Connected: {asyncio.run(_check_connection())}")
            except Exception as e:
                st.error(f"Connection failed: {e}")
    st.divider()
    st.caption("Data connections in play")
    for key, conn in config.CONNECTIONS.items():
        st.code(f"{key} -> {conn['slug']}", language=None)
    st.divider()
    st.caption("Example questions")
    for q in EXAMPLE_QUESTIONS:
        if st.button(q, key=f"ex_{hash(q)}"):
            st.session_state["question"] = q

question = st.text_area(
    "What do you want audited?",
    value=st.session_state.get("question", DEFAULT_QUESTION),
    height=100,
)

if st.button("🛡️ Run audit", type="primary"):
    trace_box = st.container()
    trace_box.subheader("Live reasoning trace")
    status = trace_box.status("Auditing…", expanded=True)

    def on_event(kind: str, detail: str) -> None:
        icon = {"note": "💭", "tool": "🔧", "status": "•"}.get(kind, "•")
        if kind == "note":
            status.markdown(f"💭 **{detail}**")  # the model's own reasoning — emphasized
        else:
            status.write(f"{icon} {detail}")

    try:
        result = asyncio.run(run(question, on_event=on_event))
        status.update(label="Audit complete", state="complete")
        st.session_state["result"] = result
    except Exception as e:
        status.update(label="Audit failed", state="error")
        st.exception(e)

result = st.session_state.get("result")
if result is not None:
    st.divider()
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Findings")
        st.markdown(result.report)
    with right:
        for path in result.chart_paths or []:
            st.image(path, use_container_width=True)
    with st.expander(f"💭 The model's reasoning ({len(result.notes)} notes)"):
        for i, note in enumerate(result.notes or [], 1):
            st.markdown(f"{i}. {note}")
    with st.expander(f"🔍 Generated SQL — the LLM wrote every one ({len(result.sql_log)} queries)"):
        for label, sql in result.sql_log or []:
            st.markdown(f"**{label}**")
            st.code(sql, language="sql")
    st.caption(f"Outputs saved to `{result.out_dir}`")
