"""Streamlit entry point for the Accounts Payable AI Employee UI."""

from __future__ import annotations

import streamlit as st

import api_client

st.set_page_config(
    page_title="AP AI Employee",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="expanded",
)

GLOBAL_CSS = """
<style>
/* Hide Streamlit right-side deploy/toolbar actions while keeping stExpandSidebarButton visible */
[data-testid="stDecoration"],
[data-testid="stToolbarActions"],
[data-testid="stAppDeployButton"],
[data-testid="stMainMenu"] {
    display: none !important;
}

/* Light grey canvas matching clean SaaS dashboard */
.stApp {
    background-color: #F4F6F5;
    color: #0F172A;
    font-size: 16px;
}

/* Centered fluid workspace with balanced padding and no dead side voids */
.block-container {
    width: 100% !important;
    max-width: 1280px !important;
    margin-left: auto !important;
    margin-right: auto !important;
    padding: 1.5rem 2rem 2rem 2rem !important;
}

[data-testid="stVerticalBlock"] {
    gap: 0.75rem;
}

/* Thin, consistent anchored sidebar */
section[data-testid="stSidebar"] {
    background-color: #FFFFFF;
    border-right: 1px solid #E5E7EB;
    min-width: 240px !important;
    max-width: 270px !important;
}

/* Equal-height horizontal KPI card rows */
div[data-testid="stHorizontalBlock"]:has(.ap-kpi-card) {
    align-items: stretch !important;
}
div[data-testid="stHorizontalBlock"]:has(.ap-kpi-card) > div[data-testid="stColumn"] > div,
div[data-testid="stHorizontalBlock"]:has(.ap-kpi-card) div[data-testid="stVerticalBlockBorderWrapper"] {
    height: 100% !important;
}

/* White rounded bordered cards with consistent p-6 feel */
div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #FFFFFF;
    border: 1px solid #E5E7EB !important;
    border-radius: 12px !important;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    padding: 1.15rem 1.35rem !important;
}

/* Fluid, projector-ready high-contrast typography without squeezing */
h1 {
    color: #0F172A !important;
    font-size: clamp(1.55rem, 2.4vw, 2.05rem) !important;
    line-height: 1.25 !important;
    letter-spacing: -0.015em;
    margin-bottom: 0.25rem !important;
    overflow-wrap: break-word;
}
h2, h3 {
    color: #0F172A !important;
    font-size: clamp(1.15rem, 1.7vw, 1.4rem) !important;
    line-height: 1.3 !important;
    letter-spacing: -0.01em;
    overflow-wrap: break-word;
}
[data-testid="stMetricLabel"] {
    color: #64748B !important;
    font-size: 0.92rem !important;
    font-weight: 600 !important;
}
[data-testid="stMetricValue"] {
    color: #0F172A !important;
    font-size: 1.75rem !important;
    font-weight: 700 !important;
}
[data-testid="stCaptionContainer"] {
    color: #64748B !important;
    font-size: 0.88rem !important;
}

/* Horizontal overflow safety for wide tables */
[data-testid="stDataFrame"] {
    width: 100% !important;
    overflow-x: auto !important;
}

/* Soft rounded buttons */
.stButton > button {
    border-radius: 10px !important;
    font-weight: 600 !important;
    font-size: 0.95rem !important;
    padding: 0.5rem 1.1rem !important;
}

/* Tighten checkbox spacing with label */
[data-testid="stCheckbox"] label {
    gap: 0.45rem !important;
    align-items: center !important;
}

/* Tabs readability */
button[data-baseweb="tab"] {
    font-size: 0.98rem !important;
    font-weight: 600 !important;
}
</style>
"""

st.markdown(GLOBAL_CSS, unsafe_allow_html=True)


def render_sidebar() -> None:
    """Render clean sidebar with app icon + title, mode badge, and compact health dot."""
    with st.sidebar:
        mock_mode = api_client.is_mock_mode()
        badge_bg = "#FEF3C7" if mock_mode else "#DCFCE7"
        badge_fg = "#92400E" if mock_mode else "#166534"
        badge_txt = "MOCK" if mock_mode else "LIVE"

        st.markdown(
            f"<div style='display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px;'>"
            f"<span style='font-size:1.3rem;font-weight:700;color:#0F172A;'>🧾 AP AI Employee</span>"
            f"<span style='background:{badge_bg};color:{badge_fg};padding:2px 10px;"
            f"border-radius:999px;font-weight:700;font-size:0.78rem;'>{badge_txt}</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
        st.caption("AI reads. Python decides. Humans judge.")

        try:
            with st.spinner("Checking backend health..."):
                health = api_client.health()
            db_state = health.get("database") or "unknown"
            vendors_loaded = health.get("vendors_loaded")
            vendors_label = vendors_loaded if vendors_loaded is not None else "-"
            st.markdown(
                f"<span style='color:#15803D;font-weight:600;font-size:0.9rem;'>● Healthy</span> "
                f"<span style='color:#64748B;font-size:0.85rem;'>({db_state} · {vendors_label} vendors)</span>",
                unsafe_allow_html=True,
            )
        except api_client.ApiError as exc:
            st.markdown(
                "<span style='color:#B91C1C;font-weight:600;font-size:0.9rem;'>● Unreachable</span>",
                unsafe_allow_html=True,
            )
            st.caption(api_client.friendly_error(exc))

        if not mock_mode:
            st.caption(f"API: {api_client.get_api_url()}")


pages = [
    st.Page("pages/1_Upload.py", title="Upload", icon="📤", default=True),
    st.Page("pages/2_Review_Queue.py", title="Review Queue", icon="🧐"),
    st.Page("pages/3_Dashboard.py", title="Dashboard", icon="📊"),
    st.Page("pages/4_Audit_Trail.py", title="Audit Trail", icon="📜"),
]

nav = st.navigation(pages, position="sidebar", expanded=True)
render_sidebar()
nav.run()
