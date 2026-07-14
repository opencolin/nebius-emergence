"""Verification result cards."""

from __future__ import annotations

import streamlit as st

from models.verification import CheckStatus, VerificationCard

STATUS_ICON = {
    CheckStatus.PASS: "✅",
    CheckStatus.WARN: "⚠️",
    CheckStatus.FAIL: "❌",
    CheckStatus.SKIP: "⏭️",
}


def render_cards(cards: list[VerificationCard]) -> None:
    cols = st.columns(2)
    for i, card in enumerate(cards):
        with cols[i % 2]:
            icon = STATUS_ICON.get(card.status, "❓")
            with st.expander(f"{icon} **{card.label}** — {card.score:.0f}%", expanded=card.status == CheckStatus.FAIL):
                st.markdown(f"**Status:** {card.status.value.upper()}")
                st.markdown("**Reasoning**")
                st.write(card.reasoning)
                if card.evidence:
                    st.markdown("**Evidence**")
                    for e in card.evidence:
                        st.markdown(f"- {e}")
                if card.validation_sql:
                    st.markdown("**Generated Validation SQL**")
                    st.code(card.validation_sql, language="sql")
                if card.results_preview:
                    st.markdown("**Results**")
                    st.text(card.results_preview)
                if card.recommendation:
                    st.markdown("**Recommendation**")
                    st.info(card.recommendation)
