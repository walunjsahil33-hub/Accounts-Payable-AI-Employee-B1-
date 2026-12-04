"""Page 4: Append-only chronological audit trail for an invoice."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from typing import Any

import pandas as pd
import streamlit as st

import api_client
from api_client import ApiError


def _load_all_invoices() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page = 1
    while True:
        res = api_client.list(page=page, page_size=100)
        batch = res.get("items") or []
        items.extend(batch)
        total_pages = int(res.get("total_pages") or 0)
        if page >= total_pages or not batch:
            break
        page += 1
    return items


def _format_timestamp(raw: str | None) -> str:
    if not raw:
        return "-"
    try:
        normalized = raw.replace("Z", "+00:00") if raw.endswith("Z") else raw
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
            return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return raw


def _actor_colors(actor: str) -> tuple[str, str]:
    lowered = actor.strip().lower()
    if lowered == "system":
        return ("#E2E8F0", "#334155")
    if lowered == "ai":
        return ("#DBEAFE", "#1E40AF")
    if lowered.startswith("human:"):
        return ("#DCFCE7", "#166534")
    return ("#F1F5F9", "#475569")


def _render_actor_badge(actor: str) -> None:
    bg, fg = _actor_colors(actor)
    st.markdown(
        f"<span style='background-color:{bg};color:{fg};padding:3px 10px;"
        f"border-radius:999px;font-weight:600;font-size:0.88rem;'>{escape(actor)}</span>",
        unsafe_allow_html=True,
    )


def _style_actor_column(df: pd.DataFrame) -> Any:
    def _cell_style(val: Any) -> str:
        bg, fg = _actor_colors(str(val or ""))
        return f"background-color: {bg}; color: {fg}; font-weight: 600;"

    return df.style.map(_cell_style, subset=["actor"])


st.header("Audit Trail")
st.caption("View the append-only chronological processing, review, and email history for any invoice.")

invoices: list[dict[str, Any]] = []
list_error: ApiError | None = None
try:
    with st.spinner("Loading invoice list..."):
        invoices = _load_all_invoices()
except ApiError as exc:
    list_error = exc

if list_error is not None:
    st.warning(f"Could not load invoice list — {api_client.friendly_error(list_error)}")

with st.container(border=True):
    sel_col, txt_col = st.columns([1.4, 1])

    with sel_col:
        if invoices:
            id_options = [item["invoice_id"] for item in invoices]
            labels = {
                item["invoice_id"]: (
                    f"{item['invoice_id']} · {item.get('invoice_number') or '-'} · "
                    f"{item.get('vendor_name') or 'Unknown Vendor'} ({item.get('status') or '-'})"
                )
                for item in invoices
            }
            dropdown_id = st.selectbox(
                "Select an invoice",
                options=id_options,
                format_func=lambda inv_id: labels.get(inv_id, inv_id),
                key="audit_selected_invoice_id",
            )
        else:
            dropdown_id = ""
            st.info("No invoices loaded yet. Process invoices on the Upload page or type an ID on the right.")

    with txt_col:
        typed_id = st.text_input(
            "Or type an invoice_id",
            placeholder="e.g. INV-DEMO-0029",
            key="audit_typed_invoice_id",
        ).strip()

target_id = typed_id or dropdown_id
if not target_id:
    st.stop()

try:
    with st.spinner(f"Loading audit history for {target_id}..."):
        audit_res = api_client.audit(target_id)
except ApiError as exc:
    if exc.status_code == 404 or exc.code == "NOT_FOUND":
        st.warning(
            f"Invoice '{target_id}' was not found (404). Please check the invoice ID and try again."
        )
    else:
        st.error(api_client.friendly_error(exc))
    st.stop()

events = sorted(audit_res.get("events") or [], key=lambda e: int(e.get("audit_id") or 0))

if not events:
    st.info(f"No audit events recorded yet for {target_id}.")
    st.stop()

with st.container(border=True):
    st.subheader(f"Audit History: {audit_res.get('invoice_id', target_id)}")
    table_rows = [
        {
            "audit_id": ev.get("audit_id"),
            "created_at": _format_timestamp(ev.get("created_at")),
            "event_type": ev.get("event_type") or "-",
            "actor": ev.get("actor") or "-",
        }
        for ev in events
    ]
    st.dataframe(_style_actor_column(pd.DataFrame(table_rows)), width="stretch", hide_index=True)

st.subheader("Event Timeline")
for ev in events:
    audit_id = ev.get("audit_id", "-")
    created_readable = _format_timestamp(ev.get("created_at"))
    event_type = ev.get("event_type") or "-"
    actor = str(ev.get("actor") or "-")
    details = ev.get("details") if isinstance(ev.get("details"), dict) else {"value": ev.get("details")}

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([0.8, 1.8, 1.5, 1.4])
        c1.markdown(f"**#{audit_id}**")
        c2.write(created_readable)
        c3.markdown(f"`{escape(str(event_type))}`")
        with c4:
            _render_actor_badge(actor)

        with st.expander("Details JSON", expanded=False):
            st.json(details)
