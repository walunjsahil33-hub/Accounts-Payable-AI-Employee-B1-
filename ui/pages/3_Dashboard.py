"""Page 3: Operational metrics, charts, and editable hours-saved estimator."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import pandas as pd
import streamlit as st

import api_client
from api_client import ApiError

PCT_QUANT = Decimal("0.01")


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
def _load_exception_rule_counts(cache_key: tuple[Any, ...]) -> tuple[dict[str, int], int, list[str]]:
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
            errors.append(f"{inv_id}: {api_client.friendly_error(exc)}")
            continue
        rule_results = ((detail.get("decision") or {}).get("rule_results")) or []
        for rule in rule_results:
            if not bool(rule.get("passed", True)):
                code = str(rule.get("code") or "UNKNOWN")
                counts[code] += 1

    return dict(counts), len(target_ids), errors


def _metric_card(col: Any, label: str, value: Any, caption: str) -> None:
    with col:
        with st.container(border=True):
            st.markdown("<div class='ap-kpi-card'></div>", unsafe_allow_html=True)
            st.metric(label, value)
            st.caption(caption)


header_col, refresh_col = st.columns([5, 1])
with header_col:
    st.header("Dashboard")
    st.caption("Live backend statistics from GET /stats and failed-rule breakdown from exception details.")
with refresh_col:
    st.write("")
    if st.button("Refresh", width="stretch"):
        st.cache_data.clear()
        st.rerun()

try:
    with st.spinner("Loading dashboard statistics..."):
        stats_data = api_client.stats()
except ApiError as exc:
    st.error(api_client.friendly_error(exc))
    st.stop()

total_invoices = int(stats_data.get("total_invoices") or 0)
if total_invoices == 0:
    st.info("No invoices have been processed yet. Open the Upload page to process demo or uploaded invoices.")
    st.stop()

by_decision = stats_data.get("by_decision") or {}
by_status = stats_data.get("by_status") or {}

auto_count = int(by_decision.get("AUTO_APPROVE") or 0)
flagged_count = int(by_decision.get("FLAG") or 0)
rejected_count = int(by_decision.get("REJECT") or 0)

auto_pct = (
    (Decimal(auto_count) / Decimal(total_invoices) * Decimal("100"))
    .quantize(PCT_QUANT, rounding=ROUND_HALF_UP)
)

# ---------------------------------------------------------------------------
# Hours saved (editable planning assumptions)
# ---------------------------------------------------------------------------
with st.container(border=True):
    st.subheader("Hours Saved")
    st.caption("Estimate - editable assumptions")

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
            "Minutes per flagged review (with AI system)",
            min_value=0,
            value=5,
            step=1,
            key="dash_min_flagged_review",
        )

    clean_count = auto_count
    exceptions_count = flagged_count + rejected_count
    manual_minutes = Decimal(clean_count * int(min_clean) + exceptions_count * int(min_exception_manual))
    system_minutes = Decimal(flagged_count * int(min_flagged_review))
    hours_saved = ((manual_minutes - system_minutes) / Decimal("60")).quantize(
        PCT_QUANT, rounding=ROUND_HALF_UP
    )
    st.caption(
        f"Formula: ({clean_count} clean × {int(min_clean)} min + "
        f"{exceptions_count} exceptions × {int(min_exception_manual)} min − "
        f"{flagged_count} flagged × {int(min_flagged_review)} min) / 60"
    )

# ---------------------------------------------------------------------------
# Metric cards (4 per row inside white bordered cards)
# ---------------------------------------------------------------------------
r1c1, r1c2, r1c3, r1c4 = st.columns(4)
_metric_card(r1c1, "Total Invoices", total_invoices, "Invoices in backend")
_metric_card(r1c2, "Auto-Approved %", f"{auto_pct}%", "Share passing all checks")
_metric_card(r1c3, "Flagged Invoices", flagged_count, "Routed for human review")
_metric_card(r1c4, "Rejected Invoices", rejected_count, "Hard-stop rule failures")

money_protected_raw = stats_data.get("money_protected")
money_protected_display = (
    "Not available yet"
    if money_protected_raw is None
    else api_client.money(money_protected_raw)
)

r2c1, r2c2, r2c3, r2c4 = st.columns(4)
_metric_card(
    r2c1,
    "Total Invoice Value",
    api_client.money(stats_data.get("total_invoice_value")),
    "Sum of extracted totals",
)
_metric_card(
    r2c2,
    "Value of flagged invoices",
    api_client.money(stats_data.get("flagged_invoice_value")),
    "FLAG + REJECT invoice value",
)
_metric_card(
    r2c3,
    "Money Protected",
    money_protected_display,
    "Awaiting validated formula",
)
_metric_card(
    r2c4,
    "Estimated Hours Saved",
    f"{hours_saved} hrs",
    "Estimate - editable assumptions",
)

# ---------------------------------------------------------------------------
# Charts inside cards
# ---------------------------------------------------------------------------
chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    with st.container(border=True):
        st.subheader("Decisions")
        dec_df = pd.DataFrame(
            {
                "Decision": ["AUTO_APPROVE", "FLAG", "REJECT"],
                "Count": [auto_count, flagged_count, rejected_count],
            }
        ).set_index("Decision")
        st.bar_chart(dec_df, color="#1F6F5B")

with chart_col2:
    with st.container(border=True):
        st.subheader("Statuses")
        if by_status:
            status_df = pd.DataFrame(
                [{"Status": k, "Count": int(v)} for k, v in by_status.items()]
            ).set_index("Status")
            st.bar_chart(status_df, color="#1F6F5B")
        else:
            st.caption("No status counts returned.")

with st.container(border=True):
    st.subheader("Exceptions by Type")
    cache_key = (
        api_client.is_mock_mode(),
        api_client.get_api_url(),
        total_invoices,
        flagged_count,
        rejected_count,
    )
    try:
        with st.spinner("Loading exception breakdown..."):
            rule_counts, inspected_count, detail_errors = _load_exception_rule_counts(cache_key)
    except ApiError as exc:
        st.error(f"Could not load exception details — {api_client.friendly_error(exc)}")
    else:
        if detail_errors:
            st.warning(f"Could not inspect {len(detail_errors)} exception invoice(s): " + "; ".join(detail_errors))
        if rule_counts:
            sorted_rules = sorted(rule_counts.items(), key=lambda pair: (-pair[1], pair[0]))
            exc_df = pd.DataFrame(
                [{"Rule Code": code, "Count": count} for code, count in sorted_rules]
            ).set_index("Rule Code")
            st.bar_chart(exc_df, color="#1F6F5B")
            st.caption(
                f"Counted failed rule codes across {inspected_count} FLAG/REJECT invoice(s) (cached for 60s)."
            )
        else:
            st.caption("No failed rules found on FLAG/REJECT invoices.")
