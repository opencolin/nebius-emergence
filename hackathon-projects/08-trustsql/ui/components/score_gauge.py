"""Confidence score gauge."""

from __future__ import annotations

import streamlit as st

from config.settings import get_settings


def render_score_gauge(score: float, label: str) -> None:
    thresholds = get_settings().confidence_weights.get("thresholds", {})
    green = thresholds.get("green", 80)
    yellow = thresholds.get("yellow", 50)

    if score >= green:
        color = "#22c55e"
        emoji = "🟢"
    elif score >= yellow:
        color = "#eab308"
        emoji = "🟡"
    else:
        color = "#ef4444"
        emoji = "🔴"

    st.markdown(
        f"""
        <div style="text-align:center;padding:2rem;border-radius:12px;
        background:linear-gradient(135deg,{color}22,{color}11);border:2px solid {color};">
        <div style="font-size:4rem;font-weight:800;color:{color};">{score:.0f}%</div>
        <div style="font-size:1.2rem;color:#666;">{emoji} {label}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
