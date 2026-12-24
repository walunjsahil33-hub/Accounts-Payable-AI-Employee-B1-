"""Page 4: Append-only chronological activity timeline for an invoice."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from typing import Any
from zoneinfo import ZoneInfo

import streamlit as st

import api_client
from api_client import ApiError
import labels
import theme

theme.apply_theme()

IST_ZONE = ZoneInfo("Asia/Kolkata")

AUDIT_PAGE_CSS = """
<span class="ap-css-hook"></span>
<style>
div[class*="st-key-audit_timeline_wrap"] {
    position: relative;
}
div[class*="st-key-audit_timeline_wrap"]::before {
    content: "";
    position: absolute;
    left: 15px;
    top: 28px;
    bottom: 28px;
    width: 2px;
    background-color: #D5DCE4;
    z-index: 0;
}
div[class*="st-key-audit_timeline_wrap"] [data-testid="stHorizontalBlock"] {
    align-items: flex-start !important;
    gap: 10px !important;
}
div[class*="st-key-audit_timeline_wrap"] [data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:first-of-type {
    flex: 0 0 32px !important;
    min-width: 32px !important;
    max-width: 32px !important;
    z-index: 1;
}
div[class*="st-key-audit_timeline_wrap"] [data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:last-of-type {
    flex: 1 1 0% !important;
    min-width: 0 !important;
}
</style>
"""
st.markdown(AUDIT_PAGE_CSS, unsafe_allow_html=True)

STATUS_TO_PILL_KIND: dict[str, str] = {
    "AUTO_APPROVE": "ok",
    "PROCESSED": "ok",
    "PAID_SCHEDULED": "ok",
    "FLAG": "warn",
    "NEEDS_REVIEW": "warn",
    "REJECT": "bad",
    "REJECTED": "bad",
    "PROCESSING_FAILED": "bad",
    "UPLOADED": "info",
    "PROCESSING": "info",
}

TIMELINE_DOT_COLORS: dict[str, str] = {
    "system": "#8D99AE",
    "ai": "#17A2B8",
    "review": "#F2A93B",
    "approved": "#1F8A5B",
    "email": "#6C63FF",
}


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


def _format_ist_timestamp(raw: str | None) -> str:
    if not raw:
        return "-"
    try:
        normalized = raw.replace("Z", "+00:00") if raw.endswith("Z") else raw
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        ist_dt = dt.astimezone(IST_ZONE)
        hour_12 = ist_dt.strftime("%I").lstrip("0") or "12"
        return f"{ist_dt.strftime('%d %b %Y')}, {hour_12}:{ist_dt.strftime('%M %p')}"
    except ValueError:
        return raw


def _friendly_actor(actor: str) -> tuple[str, tuple[str, str, str]]:
    clean = actor.strip()
    lowered = clean.lower()
    if lowered == "system":
        return ("System", ("#EDF2F7", "#475569", "#D7E0EA"))
    if lowered == "ai":
        return ("Document reader", ("#E7F4F7", "#146C7C", "#BEE3EC"))
    if lowered.startswith("human:"):
        name = clean.split(":", 1)[1].strip() or "Reviewer"
        return (name, ("#E8F6EE", "#1F6F5B", "#BEE5CF"))
    return (clean or "-", ("#EDF2F7", "#475569", "#D7E0EA"))


def _actor_pill_html(display_name: str, colors: tuple[str, str, str]) -> str:
    bg, fg, border = colors
    return (
        f"<span style='background-color:{bg};color:{fg};border:1px solid {border};"
        f"padding:3px 11px;border-radius:999px;font-weight:700;font-size:0.8rem;"
        f"display:inline-block;white-space:nowrap;'>{escape(display_name)}</span>"
    )


def _format_readable_value(key: str, val: Any) -> str:
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, list):
        if not val:
            return "None"
        if key == "failed_rules":
            return ", ".join(labels.label(str(code)) for code in val)
        return ", ".join(_format_readable_value(key, item) for item in val)
    if isinstance(val, dict):
        if not val:
            return "None"
        parts = [
            f"{str(sub_k).replace('_', ' ').capitalize()}: {_format_readable_value(str(sub_k), sub_v)}"
            for sub_k, sub_v in val.items()
            if sub_v is not None and sub_v != ""
        ]
        return "; ".join(parts) if parts else "None"
    if key in ("decision", "status", "new_status"):
        return labels.label(str(val))
    if key == "required_approver":
        return labels.approver_label(str(val))
    if key == "email_type":
        return str(val).replace("_", " ").capitalize()
    if key == "outcome":
        out_map = {"APPROVE": "Approved", "REJECT": "Rejected", "REQUEST_CORRECTION": "Requested correction"}
        return out_map.get(str(val).upper(), str(val))
    return str(val)


def _format_detail_items(details: Any) -> list[tuple[str, str]]:
    if not isinstance(details, dict) or not details:
        return []
    key_names = {
        "decision": "Decision",
        "status": "Status",
        "new_status": "New status",
        "failed_rules": "Issues found",
        "reasons": "Reasons",
        "required_approver": "Required approver",
        "outcome": "Review outcome",
        "comment": "Comment",
        "email_type": "Email type",
        "recipient": "Recipient",
        "subject": "Subject",
        "file_name": "File name",
    }
    skip_keys = {"review_id", "invoice_id"}
    items: list[tuple[str, str]] = []
    for k, v in details.items():
        if k in skip_keys or v is None or v == "":
            continue
        pretty_key = key_names.get(k, k.replace("_", " ").capitalize())
        pretty_val = _format_readable_value(k, v)
        items.append((pretty_key, pretty_val))
    return items


def _ensure_sentence(text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        return ""
    if cleaned.endswith((".", "!", "?")):
        return cleaned
    return f"{cleaned}."


def _event_presentation(ev: dict[str, Any], actor_raw: str, actor_name: str) -> tuple[str, str, str]:
    event_type = str(ev.get("event_type") or "").strip()
    lowered_type = event_type.lower()
    details = ev.get("details") if isinstance(ev.get("details"), dict) else {}

    if lowered_type == "invoice_uploaded":
        return ("Invoice uploaded", "Invoice received from the upload page.", "system")

    if "started" in lowered_type or lowered_type in ("invoice_processing_started", "checks_started"):
        return ("Checks started", "Automated reading and checks started for this invoice.", "system")

    if "extract" in lowered_type or "read" in lowered_type or actor_raw.strip().lower() == "ai":
        return ("Invoice read", "Key fields were read from the invoice document.", "ai")

    if lowered_type == "invoice_processed":
        title = "Checks completed"
        decision_val = str(details.get("decision") or "").upper()
        failed_rules = details.get("failed_rules")
        reasons_raw = details.get("reasons")

        reason_parts: list[str] = []
        if isinstance(reasons_raw, list) and reasons_raw:
            reason_parts = [str(r).strip().rstrip(".") for r in reasons_raw if str(r).strip()]
        elif isinstance(failed_rules, list) and failed_rules:
            reason_parts = [labels.label(str(code)) for code in failed_rules]

        if decision_val == "AUTO_APPROVE" and not reason_parts:
            return (title, "Decision: Auto-approved. All checks passed.", "approved")

        dec_label = labels.label(decision_val) if decision_val else "Completed"
        if reason_parts:
            reason_text = "; ".join(reason_parts)
            return (title, f"Decision: {dec_label}. Reason: {_ensure_sentence(reason_text)}", "review")
        return (title, f"Decision: {dec_label}.", "review" if decision_val == "FLAG" else "system")

    if lowered_type == "invoice_reviewed":
        outcome = str(details.get("outcome") or "").upper()
        comment = str(details.get("comment") or "").strip()
        if outcome == "APPROVE":
            title = f"Approved by {actor_name}"
            dot_kind = "approved"
            default_sentence = "Invoice approved and moved forward for payment scheduling."
        elif outcome == "REJECT":
            title = f"Rejected by {actor_name}"
            dot_kind = "review"
            default_sentence = "Invoice rejected during review."
        else:
            title = f"Reviewed by {actor_name}"
            dot_kind = "review"
            default_sentence = "Review decision recorded."

        sentence = _ensure_sentence(f'Decision recorded with note: "{comment}"' if comment else default_sentence)
        return (title, sentence, dot_kind)

    if lowered_type == "email_sent_simulated":
        return (
            "Email to vendor prepared",
            "Draft email prepared for review (demo only, nothing was sent).",
            "email",
        )

    friendly_title = event_type.replace("_", " ").capitalize() or "Activity recorded"
    if friendly_title.lower() == "invoice processing started":
        friendly_title = "Checks started"
        return (friendly_title, "Automated reading and checks started for this invoice.", "system")
    return (friendly_title, "Step recorded in the activity history.", "system")


def _render_timeline(events: list[dict[str, Any]]) -> None:
    with st.container(key="audit_timeline_wrap"):
        for ev in events:
            actor_raw = str(ev.get("actor") or "")
            actor_name, actor_colors = _friendly_actor(actor_raw)
            title, summary_line, dot_kind = _event_presentation(ev, actor_raw, actor_name)
            dot_color = TIMELINE_DOT_COLORS.get(dot_kind, TIMELINE_DOT_COLORS["system"])
            created_ist = _format_ist_timestamp(ev.get("created_at"))
            actor_pill = _actor_pill_html(actor_name, actor_colors)
            detail_pairs = _format_detail_items(ev.get("details"))

            dot_col, card_col = st.columns([0.05, 0.95], gap="small", vertical_alignment="top")
            with dot_col:
                st.markdown(
                    "<div style='display:flex;justify-content:center;padding-top:22px;'>"
                    f"<span style='width:14px;height:14px;border-radius:999px;background:{dot_color};"
                    f"border:2px solid #F4F2EA;box-shadow:0 0 0 1px {dot_color};display:inline-block;'></span>"
                    "</div>",
                    unsafe_allow_html=True,
                )

            with card_col:
                with st.container(border=True):
                    st.markdown(
                        "<div style='display:flex;justify-content:space-between;align-items:center;"
                        "gap:16px;flex-wrap:wrap;'>"
                        "<div style='min-width:220px;flex:1;'>"
                        f"<div style='font-weight:700;font-size:0.98rem;color:#14213D;margin-bottom:3px;'>"
                        f"{escape(title)}</div>"
                        f"<div style='font-size:0.9rem;color:#6B7785;line-height:1.4;'>"
                        f"{escape(summary_line)}</div>"
                        "</div>"
                        "<div style='text-align:right;flex-shrink:0;'>"
                        f"<div>{actor_pill}</div>"
                        f"<div style='color:#6B7785;font-size:0.81rem;margin-top:5px;white-space:nowrap;'>"
                        f"{escape(created_ist)}</div>"
                        "</div>"
                        "</div>",
                        unsafe_allow_html=True,
                    )

                    if detail_pairs:
                        with st.expander("Details", expanded=False):
                            for key_label, val_text in detail_pairs:
                                st.markdown(f"- **{escape(key_label)}:** {escape(val_text)}")


# ---------------------------------------------------------------------------
# Header & Selectbox Card with Aligned Status Pill
# ---------------------------------------------------------------------------
st.header("Audit Trail")
st.caption("Every step taken on an invoice, in order")

invoices: list[dict[str, Any]] = []
list_error: ApiError | None = None
try:
    with st.spinner(api_client.wait_text("Loading invoices...")):
        invoices = _load_all_invoices()
except ApiError as exc:
    list_error = exc

if list_error is not None:
    if labels.is_wakeup_error(list_error):
        st.info(labels.friendly_ui_error(list_error))
    else:
        st.warning(labels.friendly_ui_error(list_error))

invoices_by_id = {item["invoice_id"]: item for item in invoices if item.get("invoice_id")}

with st.container(border=True):
    st.caption("Invoice")
    sel_col, pill_col = st.columns([3.2, 0.9], vertical_alignment="center")

    with sel_col:
        if invoices:
            id_options = [item["invoice_id"] for item in invoices]
            labels_map = {
                item["invoice_id"]: (
                    f"{item.get('invoice_number') or item['invoice_id']} · "
                    f"{item.get('vendor_name') or 'Unknown vendor'} · {labels.label(item.get('status'))}"
                )
                for item in invoices
            }
            dropdown_id = st.selectbox(
                "Invoice",
                options=id_options,
                format_func=lambda inv_id: labels_map.get(inv_id, inv_id),
                label_visibility="collapsed",
                key="audit_selected_invoice_id",
            )
        else:
            dropdown_id = ""
            st.info("No invoices loaded yet. Process invoices on the Upload page or look up an invoice ID below.")

    pill_slot = pill_col.empty()

    with st.expander("Look up by invoice ID", expanded=False):
        typed_id = st.text_input(
            "Invoice ID",
            placeholder="Paste an invoice ID",
            label_visibility="collapsed",
            key="audit_typed_invoice_id",
        ).strip()

target_id = typed_id or dropdown_id
if not target_id:
    st.stop()

try:
    with st.spinner(api_client.wait_text("Loading history...")):
        audit_res = api_client.audit(target_id)
except ApiError as exc:
    if exc.status_code == 404 or exc.code == "NOT_FOUND":
        st.warning("That invoice was not found. Please check the invoice ID and try again.")
    else:
        labels.show_api_error(exc)
    st.stop()

selected_inv = invoices_by_id.get(target_id)
status_code = str(selected_inv.get("status") or "") if selected_inv else ""
if not status_code:
    try:
        detail_res = api_client.get(target_id)
        status_code = str(detail_res.get("status") or "")
    except ApiError:
        status_code = ""

if status_code:
    pill_kind = STATUS_TO_PILL_KIND.get(status_code, "info")
    pill_slot.markdown(
        f"<div style='display:flex;justify-content:flex-end;align-items:center;'>"
        f"{theme.pill(labels.label(status_code), pill_kind)}"
        "</div>",
        unsafe_allow_html=True,
    )

events = sorted(audit_res.get("events") or [], key=lambda e: int(e.get("audit_id") or 0))
if not events:
    st.info("No activity recorded yet for this invoice.")
    st.stop()

_render_timeline(events)
