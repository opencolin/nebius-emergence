"""Sidebar navigation and CRAFT MCP connection."""

from __future__ import annotations

import os

import streamlit as st

from config.settings import get_settings
from tools.mcp.craft_client import CraftMCPClient
from ui.components.craft_auth import render_craft_auth


def render_sidebar() -> str:
    with st.sidebar:
        st.markdown("# TrustSQL")
        st.caption("Verify SQL results, not just syntax")
        st.divider()

        action = "verify"
        if st.button("New Verification", use_container_width=True):
            for key in ("report", "is_running", "phase_message", "phase_progress"):
                st.session_state.pop(key, None)
            st.session_state["business_question"] = ""
            st.session_state["sql_query"] = ""
            action = "new"

        if st.button("Example Dataset", use_container_width=True):
            action = "example"

        if st.button("About", use_container_width=True):
            action = "about"

        st.divider()
        st.markdown("**CRAFT MCP**")
        settings = get_settings()
        token = render_craft_auth()

        offline = st.checkbox(
            "Offline mode (DuckDB)",
            value=settings.offline_mode,
            help="Use local sample data instead of CRAFT Snowflake",
        )
        if offline:
            os.environ["TRUSTSQL_OFFLINE_MODE"] = "true"
        else:
            os.environ["TRUSTSQL_OFFLINE_MODE"] = "false"

        if st.button("Test CRAFT Connection", use_container_width=True):
            client = CraftMCPClient(access_token=token or None)
            ok, msg = client.test_connection()
            if ok:
                st.success(msg)
                conns = client.call_tool("list_data_connections", {})
                if isinstance(conns, dict) and "connections" in conns:
                    st.caption(f"{len(conns['connections'])} connections available")
            else:
                st.error(msg)

        st.divider()
        st.markdown("**Stack**")
        st.markdown("- CRAFT MCP (Snowflake)")
        st.markdown("- Nebius Token Factory")
        st.markdown("- Streamlit")

        if offline:
            mode = "Offline"
        elif token:
            mode = "CRAFT MCP (live)"
        else:
            mode = "CRAFT MCP — sign in or enable offline"
        st.caption(f"Data mode: **{mode}**")

    return action
