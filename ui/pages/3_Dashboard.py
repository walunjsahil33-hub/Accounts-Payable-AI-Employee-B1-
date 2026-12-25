"""Page 3: Operational metrics, charts, and editable hours-saved estimator."""

from __future__ import annotations

import base64
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

import api_client
from api_client import ApiError
import labels
import theme

theme.apply_theme()

UI_DIR = Path(__file__).resolve().parent.parent
SHIELD_SVG_PATH = UI_DIR / "assets" / "shield_check.svg"
PCT_QUANT = Decimal("0.01")


def _svg_data_uri(svg_path: Path) -> str:
    if not svg_path.exists():
        return ""
    encoded = base64.b64encode(svg_path.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def _list_by_decision(decision_filter: str) -> list[str]:
    invoice_ids: list[str] = []
    page = 1
    while True:
        res = api_client.list(decision=decision_filter, page=page, page_size=100)
        items = res.get("items") or []
        for item in items:
            inv_id = item.get("invoice_id")
            if inv_id:
                invoice_ids.append(inv_id)
        total_pages = int(res.get("total_pages") or 0)
        if page >= total_pages or not items:
            break
        page += 1
    return invoice_ids


@st.cache_data(ttl=60, show_spinner=False)
def _load_exception_rule_counts(cache_key: tuple[Any, ...]) -> tuple[dict[str, int], list[str]]:
    """Fetch failed rule_results counts from FLAG and REJECT invoices only."""
    _ = cache_key
    flag_ids = _list_by_decision("FLAG")
    reject_ids = _list_by_decision("REJECT")
    target_ids = list(dict.fromkeys(flag_ids + reject_ids))

    counts: Counter[str] = Counter()
    errors: list[str] = []

    for inv_id in target_ids:
        try:
            detail = api_client.get(inv_id)
        except ApiError as exc:
            errors.append(f"{inv_id}: {labels.friendly_ui_error(exc)}")
            continue
        rule_results = ((detail.get("decision") or {}).get("rule_results")) or []
        for rule in rule_results:
            if not bool(rule.get("passed", True)):
                code = str(rule.get("code") or "UNKNOWN")
                counts[code] += 1

    return dict(counts), errors


def _format_pct(pct: Decimal) -> str:
    if pct == pct.to_integral_value():
        return f"{pct:.0f}%"
    return f"{pct}%"


header_col, refresh_col = st.columns([5, 1], vertical_alignment="center")
with header_col:
    st.header("Dashboard")
    st.caption("How the AP Employee is performing on this batch")
with refresh_col:
    if st.button("Refresh", width="stretch"):
        st.cache_data.clear()
        st.rerun()

try:
    with st.spinner(api_client.wait_text("Loading dashboard metrics...")):
        stats_data = api_client.stats()
except ApiError as exc:
    labels.show_api_error(exc)
    st.stop()

total_invoices = int(stats_data.get("total_invoices") or 0)
if total_invoices == 0:
    st.info("No invoices have been processed yet. Open Upload to process invoices.")
    st.stop()

by_decision = stats_data.get("by_decision") or {}

auto_count = int(by_decision.get("AUTO_APPROVE") or 0)
flagged_count = int(by_decision.get("FLAG") or 0)
rejected_count = int(by_decision.get("REJECT") or 0)

auto_pct = (
    (Decimal(auto_count) / Decimal(total_invoices) * Decimal("100"))
    .quantize(PCT_QUANT, rounding=ROUND_HALF_UP)
)

min_clean_val = int(st.session_state.get("dash_min_clean", 7))
min_exception_val = int(st.session_state.get("dash_min_exception_manual", 45))
min_flagged_val = int(st.session_state.get("dash_min_flagged_review", 5))

clean_count = auto_count
exceptions_count = flagged_count + rejected_count
manual_minutes = Decimal(clean_count * min_clean_val + exceptions_count * min_exception_val)
system_minutes = Decimal(flagged_count * min_flagged_val)
hours_saved = ((manual_minutes - system_minutes) / Decimal("60")).quantize(
    PCT_QUANT, rounding=ROUND_HALF_UP
)

# ---------------------------------------------------------------------------
# 1) 4 Gradient KPI Cards (Uniform Height, Single-Line Value & Label)
# ---------------------------------------------------------------------------
theme.kpi_cards_row(
    [
        (
            "Total invoices",
            total_invoices,
            f"{api_client.money(stats_data.get('total_invoice_value'))} in value",
            "navy",
        ),
        (
            "Auto-approved",
            _format_pct(auto_pct),
            f"{auto_count} of {total_invoices} invoices",
            "green",
        ),
        (
            "Value held for review",
            api_client.money(stats_data.get("flagged_invoice_value")),
            f"{exceptions_count} invoices",
            "amber",
        ),
        (
            "Estimated hours saved",
            f"{hours_saved}",
            "Estimate",
            "teal",
        ),
    ]
)

money_protected_val = stats_data.get("money_protected")
if money_protected_val is not None:
    with st.container(border=True):
        st.metric("Money protected", api_client.money(money_protected_val))
        st.caption("Total value of invoices rejected or still waiting for review.")

# ---------------------------------------------------------------------------
# 2) Donut Chart (Decisions) + Horizontal Bar Chart (Why invoices were flagged)
# ---------------------------------------------------------------------------
left_chart_col, right_chart_col = st.columns([1.0, 1.35], gap="large")

with left_chart_col:
    with st.container(border=True):
        st.subheader("Decisions")
        dec_df = pd.DataFrame(
            [
                {
                    "Decision": labels.label("AUTO_APPROVE"),
                    "Legend": f"{labels.label('AUTO_APPROVE')}  {auto_count}",
                    "Count": max(0, auto_count),
                    "Color": "#1F8A5B",
                },
                {
                    "Decision": labels.label("FLAG"),
                    "Legend": f"{labels.label('FLAG')}  {flagged_count}",
                    "Count": max(0, flagged_count),
                    "Color": "#F2A93B",
                },
                {
                    "Decision": labels.label("REJECT"),
                    "Legend": f"{labels.label('REJECT')}  {rejected_count}",
                    "Count": max(0, rejected_count),
                    "Color": "#D9534F",
                },
            ]
        )
        donut = (
            alt.Chart(dec_df)
            .mark_arc(innerRadius=54, outerRadius=90, stroke="#FFFFFF", strokeWidth=2)
            .encode(
                theta=alt.Theta("Count:Q"),
                color=alt.Color(
                    "Legend:N",
                    scale=alt.Scale(
                        domain=dec_df["Legend"].tolist(),
                        range=dec_df["Color"].tolist(),
                    ),
                    legend=alt.Legend(title=None, orient="right", labelFontSize=13, symbolSize=120),
                ),
                tooltip=["Decision", "Count"],
            )
        )
        center_num = (
            alt.Chart(pd.DataFrame([{"txt": str(total_invoices)}]))
            .mark_text(fontSize=28, fontWeight="bold", color="#14213D", dy=-6)
            .encode(text="txt:N")
        )
        center_sub = (
            alt.Chart(pd.DataFrame([{"txt": "invoices"}]))
            .mark_text(fontSize=12, color="#6B7785", dy=16)
            .encode(text="txt:N")
        )
        st.altair_chart((donut + center_num + center_sub).properties(height=250), width="stretch")

with right_chart_col:
    with st.container(border=True):
        st.subheader("Why invoices were flagged")
        cache_key = (
            api_client.is_mock_mode(),
            api_client.get_api_url(),
            total_invoices,
            flagged_count,
            rejected_count,
        )
        try:
            with st.spinner(api_client.wait_text("Loading exception summary...")):
                rule_counts, detail_errors = _load_exception_rule_counts(cache_key)
        except ApiError as exc:
            labels.show_api_error(exc)
        else:
            if detail_errors:
                st.warning("Some exception details could not be loaded.")
            if rule_counts:
                sorted_rules = sorted(rule_counts.items(), key=lambda pair: (-pair[1], pair[0]))
                exc_df = pd.DataFrame(
                    [
                        {
                            "Issue": labels.label(code),
                            "Count": max(0, count),
                            "BarColor": "#D9534F" if code == "DUPLICATE_EXACT" else "#E8920F",
                        }
                        for code, count in sorted_rules
                    ]
                )
                bars = (
                    alt.Chart(exc_df)
                    .mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6, height=16)
                    .encode(
                        x=alt.X(
                            "Count:Q",
                            scale=alt.Scale(domainMin=0),
                            axis=alt.Axis(grid=False, labels=False, ticks=False, domain=False, title=None),
                        ),
                        y=alt.Y(
                            "Issue:N",
                            sort="-x",
                            axis=alt.Axis(labelFontSize=13, labelLimit=200, ticks=False, domain=False, title=None),
                        ),
                        color=alt.Color("BarColor:N", scale=None, legend=None),
                        tooltip=["Issue", "Count"],
                    )
                )
                labels_layer = (
                    alt.Chart(exc_df)
                    .mark_text(align="left", dx=6, fontWeight="bold", fontSize=13, color="#14213D")
                    .encode(
                        x=alt.X("Count:Q"),
                        y=alt.Y("Issue:N", sort="-x"),
                        text="Count:Q",
                    )
                )
                st.altair_chart(
                    (bars + labels_layer).properties(height=max(220, len(exc_df) * 34)),
                    width="stretch",
                )
            else:
                st.caption("No flagged or rejected checks found.")

# ---------------------------------------------------------------------------
# 3) Bottom Card: Time saved (editable estimate) with shield SVG + expander
# ---------------------------------------------------------------------------
with st.container(border=True):
    shield_uri = _svg_data_uri(SHIELD_SVG_PATH)
    top_left, top_right = st.columns([2.2, 1.3], vertical_alignment="center")
    with top_left:
        img_col, text_col = st.columns([0.15, 1.85], vertical_alignment="center")
        with img_col:
            if shield_uri:
                st.markdown(
                    f"<img src='{shield_uri}' alt='Estimate shield' style='width:44px;height:44px;'/>",
                    unsafe_allow_html=True,
                )
        with text_col:
            st.markdown(
                "<div style='font-size:1.08rem;font-weight:700;color:#1F3A5F;margin-bottom:2px;'>"
                "Time saved (editable estimate)</div>"
                f"<div style='color:#6B7785;font-size:0.92rem;'>"
                f"Based on {min_clean_val} min per clean invoice and {min_exception_val} min per exception "
                f"done by hand, minus {min_flagged_val} min per guided review.</div>",
                unsafe_allow_html=True,
            )

    with top_right:
        pills_html = (
            "<div style='display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;'>"
            + theme.pill(f"{min_clean_val} min clean", "info")
            + theme.pill(f"{min_exception_val} min exception", "info")
            + theme.pill(f"{min_flagged_val} min review", "info")
            + "</div>"
        )
        st.markdown(pills_html, unsafe_allow_html=True)

    with st.expander("Adjust time-saving estimate", expanded=False):
        a1, a2, a3 = st.columns(3)
        with a1:
            min_clean = st.number_input(
                "Minutes per clean invoice (manual)",
                min_value=0,
                value=7,
                step=1,
                key="dash_min_clean",
            )
        with a2:
            min_exception_manual = st.number_input(
                "Minutes per exception done manually",
                min_value=0,
                value=45,
                step=1,
                key="dash_min_exception_manual",
            )
        with a3:
            min_flagged_review = st.number_input(
                "Minutes per flagged review",
                min_value=0,
                value=5,
                step=1,
                key="dash_min_flagged_review",
            )

        st.caption(
            f"Calculation: ({clean_count} clean × {int(min_clean)} min + "
            f"{exceptions_count} exceptions × {int(min_exception_manual)} min − "
            f"{flagged_count} flagged × {int(min_flagged_review)} min) / 60"
        )
