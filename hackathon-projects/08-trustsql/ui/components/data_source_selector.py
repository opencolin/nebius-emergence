"""CRAFT data source picker with question-based suggestions."""

from __future__ import annotations

import streamlit as st

from tools.data_source_suggester import (
    DataSourceOption,
    format_source_catalog,
    list_all_data_sources,
    suggest_data_sources,
)


def render_data_source_selector(business_question: str) -> tuple[str, str]:
    """Return (craft_connection_slug, schema_fqn)."""
    if "all_data_sources" not in st.session_state:
        st.session_state["all_data_sources"] = list_all_data_sources()

    all_sources: list[DataSourceOption] = st.session_state["all_data_sources"]
    if not all_sources:
        st.warning("No CRAFT data connections found. Check your CRAFT sign-in or offline config.")
        return "", ""

    suggestions = suggest_data_sources(business_question, all_sources) if business_question.strip() else []

    if suggestions:
        st.markdown("**Suggested data sources** for your question:")
        for rank, src in enumerate(suggestions, start=1):
            reasons = "; ".join(src.match_reasons[:2]) if src.match_reasons else "Keyword match"
            st.markdown(
                f"{rank}. **{src.display_name}** — score {src.relevance_score:.0f} — _{reasons}_"
            )
    elif business_question.strip():
        st.caption("No strong keyword match — showing all available sources below.")

    slug_to_source = {s.slug: s for s in all_sources}
    suggested_slugs = [s.slug for s in suggestions]
    other_slugs = [s.slug for s in all_sources if s.slug not in suggested_slugs]
    ordered_slugs = suggested_slugs + other_slugs

    default_slug = st.session_state.get("craft_connection") or (
        suggested_slugs[0] if suggested_slugs else ordered_slugs[0]
    )
    if default_slug not in ordered_slugs:
        default_slug = ordered_slugs[0]
    default_index = ordered_slugs.index(default_slug)

    craft_connection = st.selectbox(
        "CRAFT Connection",
        options=ordered_slugs,
        index=default_index,
        format_func=lambda slug: slug_to_source[slug].display_name,
    )
    schema_fqn = slug_to_source[craft_connection].schema_fqn
    st.session_state["craft_connection"] = craft_connection
    st.session_state["schema_fqn"] = schema_fqn

    with st.expander(f"All data sources ({len(all_sources)})", expanded=False):
        st.markdown(format_source_catalog(all_sources))

    if st.button("Refresh connections from CRAFT", use_container_width=False):
        st.session_state["all_data_sources"] = list_all_data_sources(refresh=True)
        st.rerun()

    return craft_connection, schema_fqn
