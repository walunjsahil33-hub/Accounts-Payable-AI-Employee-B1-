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
        if key == "rule_results":
            failed_names = [
                labels.label(str(item.get("code")))
                for item in val
                if isinstance(item, dict) and item.get("passed") is False
            ]
            passed_count = sum(
                1 for item in val if isinstance(item, dict) and item.get("passed") is True
            )
            if failed_names:
                return f"{passed_count} passed; issues: {', '.join(failed_names)}"
            return f"All {passed_count} checks passed"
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
    if key in ("decision", "status", "new_status", "previous_status"):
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
        "previous_status": "Previous status",
        "new_status": "New status",
        "failed_rules": "Issues found",
        "rule_results": "Checks",
        "reasons": "Reasons",
        "required_approver": "Required approver",
        "outcome": "Review outcome",
        "comment": "Comment",
        "email_type": "Email type",
        "recipient": "Recipient",
        "subject": "Subject",
        "file_name": "File name",
        "recommended_pay_date": "Suggested pay date",
        "invoice_due_date": "Invoice due date",
        "statutory_deadline": "Statutory deadline",
        "warnings": "Notes",
        "approved_by": "Approved by",
        "summary": "Case summary prepared",
        "email_draft": "Vendor email draft prepared",
        "total": "Invoice total",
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
    event_type = str(ev.get("event_type") or "").strip().lower()
    details = ev.get("details") if isinstance(ev.get("details"), dict) else {}

    if event_type == "invoice_uploaded":
        return ("Invoice uploaded", "Invoice received from the upload page.", "system")

    if event_type in ("invoice_processing_started", "checks_started"):
        return ("Checks started", "Automated reading and checks started for this invoice.", "system")

    if event_type == "extraction_failed":
        return ("Reading failed", "The invoice text could not be read automatically.", "review")

    if event_type == "processing_failed":
        return ("Checking failed", "An error stopped checking before a decision could be made.", "review")

    if event_type in ("invoice_decision_created", "invoice_processed"):
        title = "System decision" if event_type == "invoice_decision_created" else "Checks completed"
        decision_val = str(details.get("decision") or "").upper()
        status_val = str(details.get("status") or "").upper()
        failed_rules = details.get("failed_rules")
        reasons_raw = details.get("reasons")
        rule_results = details.get("rule_results")

        reason_parts: list[str] = []
        if isinstance(reasons_raw, list) and reasons_raw:
            reason_parts = [str(r).strip().rstrip(".") for r in reasons_raw if str(r).strip()]
        elif isinstance(failed_rules, list) and failed_rules:
            reason_parts = [labels.label(str(code)) for code in failed_rules]
        elif isinstance(rule_results, list):
            reason_parts = [
                str(r.get("message") or labels.label(r.get("code"))).strip().rstrip(".")
                for r in rule_results
                if isinstance(r, dict) and r.get("passed") is False
            ]

        if decision_val == "AUTO_APPROVE" and not reason_parts:
            dot = "review" if status_val == "NEEDS_REVIEW" else "approved"
            return (title, "The system made a decision on this invoice: Auto-approved. All checks passed.", dot)

        dec_label = labels.label(decision_val) if decision_val else ""
        if reason_parts:
            prefix = f"The system made a decision on this invoice: {dec_label}." if dec_label else "The system made a decision on this invoice."
            return (title, f"{prefix} Reason: {_ensure_sentence('; '.join(reason_parts))}", "review")
        if dec_label:
            return (title, f"The system made a decision on this invoice: {dec_label}.", "review" if decision_val in ("FLAG", "REJECT") else "system")
        return (title, "The system made a decision on this invoice.", "system")

    if event_type == "approval_routed":
        approver = details.get("required_approver")
        if approver:
            return (
                "Approval routed",
                f"Routed to {labels.approver_label(str(approver))} based on the invoice amount.",
                "review",
            )
        return ("Approval routed", "Routed to an approver based on the invoice amount.", "review")

    if event_type == "payment_schedule_recommended":
        pay_date = str(details.get("recommended_pay_date") or "").strip()
        if pay_date:
            return (
                "Payment date suggested",
                f"Suggested payment date is {pay_date}, waiting for human approval.",
                "system",
            )
        return ("Payment date suggested", "A suggested payment date was prepared while waiting for approval.", "system")

    if event_type == "payment_scheduled":
        pay_date = str(details.get("recommended_pay_date") or "").strip()
        if pay_date:
            return ("Payment scheduled", f"Payment was scheduled for {pay_date}.", "approved")
        return ("Payment scheduled", "Payment scheduling was recorded after approval.", "approved")

    if event_type == "summary_generated":
        if details.get("email_draft"):
            return ("Summary prepared", "A plain-English case summary and vendor email draft were prepared.", "ai")
        return ("Summary prepared", "A plain-English case summary was prepared for reviewers.", "ai")

    if event_type in ("review_recorded", "invoice_reviewed"):
        outcome = str(details.get("outcome") or "").upper()
        comment = str(details.get("comment") or "").strip()
        if outcome == "APPROVE":
            title = f"Approved by {actor_name}"
            dot_kind = "approved"
            outcome_phrase = "approved"
        elif outcome == "REJECT":
            title = f"Rejected by {actor_name}"
            dot_kind = "review"
            outcome_phrase = "rejected"
        elif outcome == "REQUEST_CORRECTION":
            title = f"Correction requested by {actor_name}"
            dot_kind = "review"
            outcome_phrase = "correction requested"
        else:
            title = f"Reviewed by {actor_name}"
            dot_kind = "review"
            outcome_phrase = ""

        if comment and outcome_phrase:
            sentence = _ensure_sentence(f'A reviewer recorded their decision ({outcome_phrase}): "{comment}"')
        elif comment:
            sentence = _ensure_sentence(f'A reviewer recorded their decision: "{comment}"')
        elif outcome_phrase:
            sentence = f"A reviewer recorded their decision: {outcome_phrase}."
        else:
            sentence = "A reviewer recorded their decision on this invoice."
        return (title, sentence, dot_kind)

    if event_type == "email_sent_simulated":
        return (
            "Email to vendor prepared",
            "Draft email prepared for review (demo only, nothing was sent).",
            "email",
        )

    if actor_raw.strip().lower() == "ai":
        return ("Invoice read", "Key fields were read from the invoice document.", "ai")

    return ("Activity recorded", "A processing step was recorded for this invoice.", "system")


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
