"""SQL input — paste or CRAFT generate_sql."""

from __future__ import annotations

import os

import streamlit as st

from models.verification import GeneratedSQLMeta, SQLSourceMode
from tools.adapters import get_adapter


def render_sql_input(
    *,
    business_question: str,
    craft_connection: str,
    schema_fqn: str,
) -> tuple[str, SQLSourceMode, GeneratedSQLMeta | None]:
    """Return (sql_text, source_mode, generated_meta)."""
    modes = {
        "Paste your own SQL": SQLSourceMode.PASTE,
        "Generate with CRAFT": SQLSourceMode.GENERATED,
    }
    labels = list(modes.keys())
    default_idx = 0
    if st.session_state.get("sql_input_mode") in labels:
        default_idx = labels.index(st.session_state["sql_input_mode"])

    choice = st.radio(
        "SQL input method",
        labels,
        index=default_idx,
        horizontal=True,
        label_visibility="collapsed",
    )
    st.session_state["sql_input_mode"] = choice
    source_mode = modes[choice]

    if source_mode == SQLSourceMode.PASTE:
        sql_query = st.text_area(
            "SQL Query",
            value=st.session_state.get("sql_query", ""),
            height=200,
            placeholder="SELECT ...",
            label_visibility="collapsed",
        )
        st.session_state["sql_query"] = sql_query
        st.session_state.pop("generated_sql_meta", None)
        return sql_query.strip(), source_mode, None

    offline = os.getenv("TRUSTSQL_OFFLINE_MODE", "false").lower() in ("1", "true", "yes")
    if offline:
        st.info("Offline mode: using a local SQL template instead of CRAFT `generate_sql`.")

    gen_col1, gen_col2 = st.columns([1, 2])
    with gen_col1:
        generate_clicked = st.button(
            "Generate SQL",
            type="primary",
            use_container_width=True,
            disabled=not business_question.strip(),
        )
    with gen_col2:
        st.caption("Uses CRAFT MCP `generate_sql` scoped to your selected connection/schema.")

    if generate_clicked:
        if not business_question.strip():
            st.error("Enter a business question in Step 1 first.")
        else:
            with st.spinner("Generating SQL via CRAFT..."):
                try:
                    adapter = get_adapter()
                    meta = adapter.generate_sql(
                        business_question.strip(),
                        connection=craft_connection,
                        schema_fqn=schema_fqn,
                    )
                    st.session_state["generated_sql_meta"] = {
                        "sql": meta.sql,
                        "explanation": meta.explanation,
                        "assumptions": meta.assumptions,
                    }
                    st.session_state["sql_query"] = meta.sql
                except Exception as exc:
                    st.error(f"SQL generation failed: {exc}")

    raw_meta = st.session_state.get("generated_sql_meta")
    generated_meta: GeneratedSQLMeta | None = None
    if raw_meta:
        generated_meta = GeneratedSQLMeta(
            sql=raw_meta.get("sql", ""),
            explanation=raw_meta.get("explanation", ""),
            assumptions=raw_meta.get("assumptions", []),
        )

    sql_query = st.text_area(
        "Generated SQL (editable)",
        value=st.session_state.get("sql_query", generated_meta.sql if generated_meta else ""),
        height=200,
        placeholder="Click **Generate SQL** to populate from your business question",
        label_visibility="collapsed",
    )
    st.session_state["sql_query"] = sql_query

    if generated_meta:
        if generated_meta.explanation:
            st.markdown(f"**CRAFT explanation:** {generated_meta.explanation}")
        if generated_meta.assumptions:
            st.markdown("**Assumptions:**")
            for assumption in generated_meta.assumptions:
                st.markdown(f"- {assumption}")

    return sql_query.strip(), source_mode, generated_meta
