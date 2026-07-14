"""Agent progress display."""

from __future__ import annotations

import streamlit as st


def render_progress(message: str, progress: float) -> None:
    st.progress(progress, text=message)


PHASE_ICONS = [
    "🧠", "🔍", "📊", "🔗", "🧪", "⚡", "📈", "✅", "📋",
]


def render_phase_log(messages: list[str]) -> None:
    with st.status("Agent thinking...", expanded=True):
        for i, msg in enumerate(messages):
            icon = PHASE_ICONS[min(i, len(PHASE_ICONS) - 1)]
            st.write(f"{icon} {msg}")
