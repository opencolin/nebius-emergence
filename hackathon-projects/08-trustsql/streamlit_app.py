"""
TrustSQL — AI Agent for SQL Output Verification
Emergence AI + Nebius Token Factory Hackathon
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.orchestrator import VerificationPipeline
from models.verification import DataSourceMode, VerificationRequest
from ui.components.data_source_selector import render_data_source_selector
from ui.components.progress_tracker import render_phase_log, render_progress
from ui.components.score_gauge import render_score_gauge
from ui.components.sidebar import render_sidebar
from ui.components.sql_input import render_sql_input
from ui.components.verification_card import render_cards
from utils.report_export import export_json, export_markdown

st.set_page_config(
    page_title="TrustSQL",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .main-header { font-size: 2.2rem; font-weight: 700; margin-bottom: 0; }
    .sub-header { color: #666; margin-top: 0; }
    div[data-testid="stTextArea"] textarea { font-family: 'SF Mono', monospace; }
    </style>
    """,
    unsafe_allow_html=True,
)


def load_examples() -> list[dict]:
    path = ROOT / "sample_data" / "examples.json"
    return json.loads(path.read_text())


def apply_example(example: dict) -> None:
    st.session_state["business_question"] = example["business_question"]
    st.session_state["sql_query"] = example["sql"]
    st.session_state["sql_input_mode"] = "Paste your own SQL"
    st.session_state["craft_connection"] = example.get("craft_connection", "")
    st.session_state["schema_fqn"] = example.get("schema_fqn", "")
    st.session_state.pop("generated_sql_meta", None)
    st.session_state.pop("report", None)


def render_about() -> None:
    st.markdown('<p class="main-header">About TrustSQL</p>', unsafe_allow_html=True)
    st.markdown(
        """
        TrustSQL verifies whether the **result** of a SQL query can be trusted —
        not just whether it runs without syntax errors.

        **Architecture**
        - **CRAFT MCP** (via `mcp.json`) — governed schema, `resolve_term`, `execute_query`
        - **Nebius Token Factory** — multi-step LLM reasoning
        - **9-phase agent pipeline** — parse → hypothesize → validate → score → report

        **Hackathon thesis:** CRAFT handles the *what* (data). Nebius handles the *why* (reasoning).
        """
    )


def render_verify_page() -> None:
    st.markdown('<p class="main-header">TrustSQL</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="sub-header">AI Agent for SQL Output Verification</p>',
        unsafe_allow_html=True,
    )

    # Step 1
    st.markdown("### Step 1 — Business Question")
    business_question = st.text_area(
        "Business Question",
        value=st.session_state.get("business_question", ""),
        height=100,
        placeholder="What was the average monthly revenue from active customers during 2025?",
        label_visibility="collapsed",
    )
    st.session_state["business_question"] = business_question

    # Step 2 — Data source with suggestions
    st.markdown("### Step 2 — Data Source")
    craft_connection, schema_fqn = render_data_source_selector(business_question)

    mode_label = (
        "Offline (DuckDB)"
        if os.getenv("TRUSTSQL_OFFLINE_MODE", "false").lower() in ("1", "true", "yes")
        else "CRAFT MCP (Snowflake)"
    )
    st.caption(f"Mode: **{mode_label}** | Connection: `{craft_connection}` | Schema: `{schema_fqn}`")

    # Step 3 — SQL input (paste or CRAFT generate_sql)
    st.markdown("### Step 3 — SQL Input")
    sql_query, sql_source, generated_meta = render_sql_input(
        business_question=business_question,
        craft_connection=craft_connection,
        schema_fqn=schema_fqn,
    )

    # Step 4
    st.markdown("### Step 4 — Run Verification")
    run_col, _ = st.columns([1, 2])
    with run_col:
        run_button = st.button("Run Verification", type="primary", use_container_width=True)

    if run_button:
        if not business_question.strip() or not sql_query.strip():
            st.error("Please provide both a business question and SQL query.")
            return

        phase_messages: list[str] = []
        progress_placeholder = st.empty()
        log_placeholder = st.empty()

        def on_phase(message: str, progress: float) -> None:
            phase_messages.append(message)
            with progress_placeholder.container():
                render_progress(message, progress)
            with log_placeholder.container():
                render_phase_log(phase_messages)

        source_mode = (
            DataSourceMode.OFFLINE
            if os.getenv("TRUSTSQL_OFFLINE_MODE", "false").lower() in ("1", "true", "yes")
            else DataSourceMode.CRAFT
        )
        request = VerificationRequest(
            business_question=business_question.strip(),
            sql=sql_query.strip(),
            craft_connection=craft_connection,
            schema_fqn=schema_fqn,
            data_source_mode=source_mode,
            sql_source=sql_source,
            generated_meta=generated_meta,
        )

        with st.spinner("Running verification agent..."):
            try:
                pipeline = VerificationPipeline(on_phase=on_phase)
                report = pipeline.run(request)
                st.session_state["report"] = report
            except Exception as e:
                st.error(f"Verification failed: {e}")
                return

    report = st.session_state.get("report")
    if report:
        st.divider()
        st.markdown("## Results")
        render_score_gauge(report.confidence_score, report.confidence_label)
        st.markdown("")
        st.markdown(f"**Summary:** {report.summary}")
        if report.sql_source == "generated":
            st.caption(f"SQL source: **CRAFT generate_sql** — {report.generated_sql_explanation}")
        st.markdown("### Verification Cards")
        st.caption("Cards below evaluate your **original SQL**. See corrected SQL validation below.")
        render_cards(report.cards)

        st.markdown("### Suggested Corrected SQL")
        if report.correction_source:
            icon = "✅" if report.corrected_sql_valid else "⚠️"
            st.caption(
                f"{icon} Source: **{report.correction_source}** — {report.correction_explanation}"
            )
        if report.corrected_sql_notes:
            if report.corrected_sql_valid:
                st.success(report.corrected_sql_notes)
            else:
                st.warning(report.corrected_sql_notes)
        st.code(report.corrected_sql, language="sql")

        col1, col2 = st.columns(2)
        with col1:
            st.download_button(
                "Download Report (Markdown)",
                export_markdown(report),
                file_name="trustsql_report.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with col2:
            st.download_button(
                "Download Report (JSON)",
                export_json(report),
                file_name="trustsql_report.json",
                mime="application/json",
                use_container_width=True,
            )

        with st.expander("MCP Tool Audit Trail"):
            for call in report.mcp_tool_calls:
                st.code(call)


def main() -> None:
    action = render_sidebar()

    if action == "about":
        render_about()
    elif action == "example":
        examples = load_examples()
        ex = examples[0]
        apply_example(ex)
        render_verify_page()
        st.success(f"Loaded example: **{ex['title']}**")
    else:
        render_verify_page()


if __name__ == "__main__":
    main()
