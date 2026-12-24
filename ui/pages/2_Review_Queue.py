"""Page 2: Human review queue for flagged and reviewed invoices."""

from __future__ import annotations

from html import escape
from typing import Any

import pandas as pd
import streamlit as st

import api_client
from api_client import ApiError
import labels
import theme

theme.apply_theme()

REVIEW_PAGE_CSS = """
<span class="ap-css-hook"></span>
<style>
div[class*="st-key-review_tab_pills"] [data-testid="stBaseButtonGroup"],
div[class*="st-key-review_tab_pills"] [role="radiogroup"] {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 8px;
    background: transparent !important;
    border: none !important;
}
div[class*="st-key-review_tab_pills"] button {
    border-radius: 999px !important;
    font-weight: 700 !important;
    font-size: 0.86rem !important;
    padding: 5px 14px !important;
    border: 1px solid transparent !important;
    box-shadow: none !important;
}
div[class*="st-key-review_tab_pills"] button:nth-of-type(1) {
    background-color: #E7F4F7 !important;
    color: #146C7C !important;
    border-color: #BEE3EC !important;
}
div[class*="st-key-review_tab_pills"] button:nth-of-type(2) {
    background-color: #FEF3DC !important;
    color: #A66A08 !important;
    border-color: #F9DDA3 !important;
}
div[class*="st-key-review_tab_pills"] button:nth-of-type(3) {
    background-color: #E8F6EE !important;
    color: #1F6F5B !important;
    border-color: #BEE5CF !important;
}
div[class*="st-key-review_tab_pills"] button:nth-of-type(4) {
    background-color: #FBEAEA !important;
    color: #B83B37 !important;
    border-color: #F2C0BE !important;
}
div[class*="st-key-review_tab_pills"] button[aria-checked="true"],
div[class*="st-key-review_tab_pills"] button[aria-pressed="true"] {
    box-shadow: 0 0 0 2px #1F3A5F !important;
}
</style>
"""
st.markdown(REVIEW_PAGE_CSS, unsafe_allow_html=True)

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

PASSED_RULE_FALLBACKS: dict[str, str] = {
    "VENDOR_UNKNOWN": "Vendor is registered",
    "GSTIN_FORMAT": "GSTIN is valid",
    "DUPLICATE_EXACT": "Not a duplicate",
    "DUPLICATE_POSSIBLE": "No possible duplicate",
    "PO_MISSING": "Purchase order found",
    "PRICE_MISMATCH": "Prices match the PO",
    "QTY_OVER_RECEIVED": "Quantity matches goods received",
    "MATHS_ERROR": "Totals add up",
    "BANK_CHANGED": "Bank details unchanged",
    "LOW_CONFIDENCE": "Reading confidence is high",
}

CHECK_PASS_SVG = (
    "<svg width='20' height='20' viewBox='0 0 20 20' fill='none' style='flex-shrink:0;'>"
    "<circle cx='10' cy='10' r='9' fill='#1F8A5B'/>"
    "<path d='M6 10.2L8.7 12.9L14.2 7.4' stroke='#FFFFFF' stroke-width='2.1' "
    "stroke-linecap='round' stroke-linejoin='round'/>"
    "</svg>"
)

CHECK_FAIL_SVG = (
    "<svg width='20' height='20' viewBox='0 0 20 20' fill='none' style='flex-shrink:0;'>"
    "<circle cx='10' cy='10' r='9' fill='#D9534F'/>"
    "<path d='M10 5.6V10.8' stroke='#FFFFFF' stroke-width='2.1' stroke-linecap='round'/>"
    "<circle cx='10' cy='13.9' r='1.15' fill='#FFFFFF'/>"
    "</svg>"
)

GROUNDED_OK_SVG = (
    "<svg width='16' height='16' viewBox='0 0 20 20' fill='none' style='flex-shrink:0;'>"
    "<circle cx='10' cy='10' r='9' fill='#1F8A5B'/>"
    "<path d='M6 10.2L8.7 12.9L14.2 7.4' stroke='#FFFFFF' stroke-width='2.2' "
    "stroke-linecap='round' stroke-linejoin='round'/>"
    "</svg>"
)

GROUNDED_WARN_SVG = (
    "<svg width='16' height='16' viewBox='0 0 20 20' fill='none' style='flex-shrink:0;'>"
    "<circle cx='10' cy='10' r='9' fill='#F2A93B'/>"
    "<path d='M10 5.6V10.8' stroke='#FFFFFF' stroke-width='2.2' stroke-linecap='round'/>"
    "<circle cx='10' cy='13.9' r='1.15' fill='#FFFFFF'/>"
    "</svg>"
)


def _status_pill(code: str | None) -> str:
    if not code or code == "-":
        return "-"
    kind = STATUS_TO_PILL_KIND.get(code, "info")
    return theme.pill(labels.label(code), kind)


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


def _extract_plain_reason(detail: dict[str, Any], fallback_decision: str | None) -> str:
    dec_obj = detail.get("decision") or {}
    rule_results = dec_obj.get("rule_results") or []
    failed_codes = [
        labels.label(r.get("code"))
        for r in rule_results
        if not bool(r.get("passed")) and r.get("code")
    ]
    if failed_codes:
        return ", ".join(failed_codes)
    reasons = dec_obj.get("reasons") or []
    if reasons:
        return str(reasons[0])
    return labels.label(fallback_decision) if fallback_decision else "-"


def _get_row_reason(item: dict[str, Any]) -> str:
    inline_reasons = item.get("reasons") or item.get("reason")
    if isinstance(inline_reasons, list) and inline_reasons:
        return str(inline_reasons[0])
    if isinstance(inline_reasons, str) and inline_reasons.strip():
        return inline_reasons.strip()

    inv_id = str(item.get("invoice_id") or "")
    if not inv_id:
        return "-"

    cache: dict[str, str] = st.session_state.setdefault("_rq_reason_cache", {})
    cache_key = f"{inv_id}:{item.get('status')}:{item.get('decision')}"
    if cache_key in cache:
        return cache[cache_key]

    try:
        detail = api_client.get(inv_id)
        reason_text = _extract_plain_reason(detail, item.get("decision"))
    except ApiError:
        reason_text = labels.label(item.get("decision")) if item.get("decision") else "-"

    cache[cache_key] = reason_text
    return reason_text


def _render_queue_table(items: list[dict[str, Any]], selected_id: str | None) -> None:
    rows_html: list[str] = []
    for item in items:
        inv_id = item.get("invoice_id")
        is_selected = selected_id is not None and inv_id == selected_id
        row_bg = "#ECFDF5" if is_selected else "#FFFFFF"
        row_border = "border-left:3px solid #1F6F5B;" if is_selected else ""
        inv_no = str(item.get("invoice_number") or inv_id or "-")
        vendor = str(item.get("vendor_name") or "Unknown vendor")
        total_str = api_client.money(item.get("total"))
        reason_str = _get_row_reason(item)
        raw_stat = str(item.get("status") or "-")
        stat_pill = _status_pill(raw_stat)

        rows_html.append(
            f"<tr style='background:{row_bg};border-bottom:1px solid #F1F5F9;{row_border}'>"
            f"<td style='padding:11px 12px;white-space:nowrap;font-weight:700;color:#14213D;'>{escape(inv_no)}</td>"
            f"<td style='padding:11px 12px;white-space:normal;word-break:break-word;min-width:170px;color:#334155;'>{escape(vendor)}</td>"
            f"<td style='padding:11px 12px;white-space:nowrap;font-weight:700;color:#14213D;'>{escape(total_str)}</td>"
            f"<td style='padding:11px 12px;white-space:normal;word-break:break-word;min-width:190px;color:#475569;'>{escape(reason_str)}</td>"
            f"<td style='padding:11px 12px;text-align:right;'>{stat_pill}</td>"
            "</tr>"
        )

    table_html = (
        "<div style='overflow-x:auto;width:100%;'>"
        "<table style='width:100%;border-collapse:collapse;font-size:0.92rem;text-align:left;'>"
        "<thead style='border-bottom:1px solid #E6E3DA;color:#6B7785;font-size:0.84rem;'>"
        "<tr>"
        "<th style='padding:8px 12px;font-weight:600;white-space:nowrap;'>Invoice</th>"
        "<th style='padding:8px 12px;font-weight:600;white-space:nowrap;'>Vendor</th>"
        "<th style='padding:8px 12px;font-weight:600;white-space:nowrap;'>Total</th>"
        "<th style='padding:8px 12px;font-weight:600;white-space:nowrap;'>Why it needs review</th>"
        "<th style='padding:8px 12px;font-weight:600;text-align:right;white-space:nowrap;'>Status</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


def _passed_rule_text(rule: dict[str, Any]) -> str:
    msg = str(rule.get("message") or "").strip()
    if msg:
        return msg
    code = str(rule.get("code") or "")
    return PASSED_RULE_FALLBACKS.get(code, "Check passed")


def _render_checks_card(rule_results: list[dict[str, Any]]) -> None:
    st.subheader("What the checks found")
    if not rule_results:
        st.caption("No check results recorded.")
        return

    failed_rules = [r for r in rule_results if not bool(r.get("passed"))]
    passed_rules = [r for r in rule_results if bool(r.get("passed"))]

    if failed_rules:
        failed_html: list[str] = []
        for r in failed_rules:
            title = labels.label(r.get("code"))
            msg = str(r.get("message") or "").strip()
            msg_html = (
                f"<div style='color:#6B7785;font-size:0.86rem;margin-top:2px;line-height:1.35;'>"
                f"{escape(msg)}</div>"
                if msg
                else ""
            )
            failed_html.append(
                "<div style='display:flex;align-items:flex-start;gap:10px;padding:7px 0;'>"
                f"<div style='padding-top:1px;'>{CHECK_FAIL_SVG}</div>"
                f"<div><div style='color:#14213D;font-weight:700;font-size:0.95rem;'>{escape(title)}</div>"
                f"{msg_html}</div>"
                "</div>"
            )
        st.markdown("".join(failed_html), unsafe_allow_html=True)

    if passed_rules:
        passed_html = "".join(
            "<div style='display:flex;align-items:center;gap:10px;padding:5px 0;'>"
            f"{CHECK_PASS_SVG}"
            f"<span style='color:#14213D;font-weight:500;font-size:0.93rem;'>{escape(_passed_rule_text(r))}</span>"
            "</div>"
            for r in passed_rules
        )
        if failed_rules:
            with st.expander(f"Checks passed ({len(passed_rules)})", expanded=False):
                st.markdown(passed_html, unsafe_allow_html=True)
        else:
            st.markdown(passed_html, unsafe_allow_html=True)


def _render_action_feedback() -> None:
    feedback = st.session_state.get("review_action_feedback")
    if not feedback:
        return

    kind = feedback.get("kind")
    if kind == "review":
        outcome = feedback.get("outcome")
        if outcome == "APPROVE":
            st.success("Invoice approved.")
        elif outcome == "REJECT":
            st.success("Invoice rejected.")
        elif outcome == "REQUEST_CORRECTION":
            st.success("Correction requested.")
        else:
            st.success("Review recorded.")
    elif kind == "email":
        st.success("Email to vendor prepared (demo, nothing is sent).")
        st.info(
            f"**To:** {feedback.get('recipient', '-')}\n\n"
            f"**Subject:** {feedback.get('subject', '-')}\n\n"
            f"**Body:** {feedback.get('body', '-')}"
        )


def _ext_text(value: Any) -> str:
    if value is None:
        return "Not printed"
    cleaned = str(value).strip()
    return cleaned if cleaned else "Not printed"


def _grounding_badge_html(
    field_key: str,
    grounding: dict[str, Any],
    evidence: dict[str, Any],
) -> str:
    if field_key not in grounding or grounding.get(field_key) is None:
        return ""
    is_grounded = bool(grounding.get(field_key))
    ev_raw = evidence.get(field_key)
    ev_text = str(ev_raw).strip() if ev_raw is not None and str(ev_raw).strip() else ""
    title_attr = f" title='{escape(ev_text)}'" if ev_text else ""

    if is_grounded:
        return (
            f"<span{title_attr} style='display:inline-flex;align-items:center;gap:6px;"
            f"color:#1F6F5B;font-weight:700;font-size:0.86rem;white-space:nowrap;'>"
            f"{GROUNDED_OK_SVG}Found in document</span>"
        )
    return (
        f"<span{title_attr} style='display:inline-flex;align-items:center;gap:6px;"
        f"color:#A66A08;font-weight:700;font-size:0.86rem;white-space:nowrap;'>"
        f"{GROUNDED_WARN_SVG}Could not verify</span>"
    )


def _split_email_draft(raw_draft: str) -> tuple[str | None, str]:
    text = raw_draft.strip()
    if not text:
        return (None, "")
    lines = text.splitlines()
    first_line = lines[0].strip()
    if first_line.lower().startswith("subject:"):
        subject = first_line.split(":", 1)[1].strip()
        rest = "\n".join(lines[1:]).lstrip("\n").strip()
        return (subject or None, rest)
    if "\n\n" in text:
        head, tail = text.split("\n\n", 1)
        if head.strip().lower().startswith("subject:"):
            return (head.split(":", 1)[1].strip() or None, tail.strip())
    return (None, text)


def _render_detail_and_actions_card(detail: dict[str, Any], invoice_id: str) -> None:
    extraction = detail.get("extraction") or {}
    decision_obj = detail.get("decision") or {}
    status_raw = str(detail.get("status") or "-")
    grounding = extraction.get("grounding") or {}
    evidence = extraction.get("evidence") or {}

    inv_heading = _ext_text(extraction.get("invoice_number"))
    if inv_heading == "Not printed":
        inv_heading = str(invoice_id)

    header_html = (
        "<div style='display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px;'>"
        f"<span style='font-size:1.3rem;font-weight:800;color:#1F3A5F;'>{escape(inv_heading)}</span>"
        f"{_status_pill(status_raw)}"
        "</div>"
    )
    st.markdown(header_html, unsafe_allow_html=True)

    summary_text = (
        detail.get("summary_text")
        or detail.get("case_summary")
        or decision_obj.get("summary_text")
        or decision_obj.get("case_summary")
    )
    if summary_text and str(summary_text).strip():
        st.markdown(
            "<div style='background:#FEF8EA;border-left:4px solid #F2A93B;border-radius:10px;"
            "padding:12px 14px;margin:6px 0 14px 0;color:#14213D;font-size:0.93rem;line-height:1.45;'>"
            f"<strong>Case summary:</strong> {escape(str(summary_text).strip())}"
            "</div>",
            unsafe_allow_html=True,
        )

    four_rows = [
        ("Invoice number", _ext_text(extraction.get("invoice_number")), "invoice_number", False),
        ("Vendor GSTIN", _ext_text(extraction.get("vendor_gstin")), "vendor_gstin", False),
        ("PO number", _ext_text(extraction.get("po_number")), "po_number", False),
        ("Total", api_client.money(extraction.get("total")), "total", True),
    ]
    rows_markup: list[str] = []
    for idx, (label_txt, val_txt, g_key, is_total) in enumerate(four_rows):
        border_bottom = "border-bottom:1px solid #EEF2F6;" if idx < len(four_rows) - 1 else ""
        val_style = "font-size:1.15rem;font-weight:800;color:#14213D;" if is_total else "font-size:0.96rem;font-weight:600;color:#14213D;"
        badge_html = _grounding_badge_html(g_key, grounding, evidence)
        rows_markup.append(
            f"<div style='display:flex;justify-content:space-between;align-items:center;"
            f"gap:12px;padding:10px 2px;{border_bottom}'>"
            "<div>"
            f"<div style='color:#6B7785;font-size:0.8rem;font-weight:600;'>{escape(label_txt)}</div>"
            f"<div style='{val_style}'>{escape(val_txt)}</div>"
            "</div>"
            f"<div>{badge_html}</div>"
            "</div>"
        )
    st.markdown("".join(rows_markup), unsafe_allow_html=True)

    warnings = [
        str(w).strip()
        for w in (extraction.get("extraction_warnings") or [])
        if w is not None and str(w).strip()
    ]
    if warnings:
        warning_text = warnings[0] if len(warnings) == 1 else "\n".join(f"- {w}" for w in warnings)
        st.warning(warning_text, icon=":material/warning:")

    in_col1, in_col2 = st.columns([1.0, 1.5], gap="small")
    with in_col1:
        reviewer = st.text_input("Reviewer name", value="Finance Manager", key=f"reviewer_{invoice_id}")
    with in_col2:
        comment = st.text_input(
            "Comment (required when rejecting or asking for correction)",
            placeholder="Enter review notes...",
            key=f"comment_{invoice_id}",
        )

    st.markdown("<div class='ap-review-actions-anchor'></div>", unsafe_allow_html=True)
    col_approve, col_reject, col_correct, col_email = st.columns(4, gap="small")

    with col_approve:
        if st.button("Approve", type="primary", width="stretch", key=f"approve_{invoice_id}"):
            if not reviewer.strip():
                st.error("Reviewer name is required.")
            else:
                try:
                    with st.spinner(api_client.wait_text("Saving approval...")):
                        res = api_client.review(
                            invoice_id,
                            reviewer.strip(),
                            "APPROVE",
                            comment.strip() or None,
                        )
                    st.session_state["review_action_feedback"] = {
                        "kind": "review",
                        **res,
                    }
                    st.session_state["_review_just_acted"] = True
                    st.rerun()
                except ApiError as exc:
                    labels.show_api_error(exc)

    with col_reject:
        if st.button("Reject", width="stretch", key=f"reject_{invoice_id}"):
            if not reviewer.strip():
                st.error("Reviewer name is required.")
            elif not comment.strip():
                st.error("A comment is required when rejecting an invoice.")
            else:
                try:
                    with st.spinner(api_client.wait_text("Saving rejection...")):
                        res = api_client.review(
                            invoice_id,
                            reviewer.strip(),
                            "REJECT",
                            comment.strip(),
                        )
                    st.session_state["review_action_feedback"] = {
                        "kind": "review",
                        **res,
                    }
                    st.session_state["_review_just_acted"] = True
                    st.rerun()
                except ApiError as exc:
                    labels.show_api_error(exc)

    with col_correct:
        if st.button("Ask for correction", width="stretch", key=f"correct_{invoice_id}"):
            if not reviewer.strip():
                st.error("Reviewer name is required.")
            elif not comment.strip():
                st.error("A comment is required when asking for a correction.")
            else:
                try:
                    with st.spinner(api_client.wait_text("Recording correction request...")):
                        res = api_client.review(
                            invoice_id,
                            reviewer.strip(),
                            "REQUEST_CORRECTION",
                            comment.strip(),
                        )
                    st.session_state["review_action_feedback"] = {
                        "kind": "review",
                        **res,
                    }
                    st.session_state["_review_just_acted"] = True
                    st.rerun()
                except ApiError as exc:
                    labels.show_api_error(exc)

    with col_email:
        if st.button("Email vendor", width="stretch", key=f"email_{invoice_id}"):
            try:
                with st.spinner(api_client.wait_text("Preparing vendor email...")):
                    res = api_client.send_email(invoice_id, "CORRECTION_REQUEST")
                st.session_state["review_action_feedback"] = {
                    "kind": "email",
                    **res,
                }
                st.session_state["_review_just_acted"] = True
                st.rerun()
            except ApiError as exc:
                labels.show_api_error(exc)

    evidence_entries = [
        (display_name, str(evidence.get(key)).strip())
        for key, display_name in (
            ("invoice_number", "Invoice No."),
            ("vendor_gstin", "GSTIN"),
            ("po_number", "Purchase order"),
            ("total", "Total"),
        )
        if evidence.get(key) is not None and str(evidence.get(key)).strip()
    ]
    line_items = extraction.get("line_items") or []
    matched_vendor = detail.get("matched_vendor")
    matched_po = detail.get("matched_po")
    matched_receipts = detail.get("matched_receipts")
    existing_review = detail.get("review")

    if (
        evidence_entries
        or line_items
        or any(v is not None for v in (matched_vendor, matched_po, matched_receipts))
        or isinstance(existing_review, dict)
    ):
        with st.expander("Line items & purchase order details", expanded=False):
            st.caption(
                f"Vendor: {_ext_text(extraction.get('vendor_name'))} · "
                f"Invoice date: {_ext_text(extraction.get('invoice_date'))} · "
                f"Due date: {_ext_text(extraction.get('due_date'))} · "
                f"Approver: {labels.approver_label(decision_obj.get('required_approver'))}"
            )
            st.caption(
                f"Subtotal: {api_client.money(extraction.get('subtotal'))} · "
                f"Tax: {api_client.money(extraction.get('tax_amount'))} · "
                f"Bank last 4: {_ext_text(extraction.get('bank_account_last4'))}"
            )
            if evidence_entries:
                st.markdown("**Where this was found**")
                for field_name, snippet in evidence_entries:
                    st.markdown(f"- **{field_name}:** {escape(snippet)}")
            if line_items:
                st.markdown("**Line items**")
                line_rows = [
                    {
                        "Description": _ext_text(item.get("description")),
                        "Quantity": _ext_text(item.get("quantity")),
                        "Unit price": api_client.money(item.get("unit_price")),
                        "Tax rate": f"{item.get('tax_rate')}%" if item.get("tax_rate") is not None else "Not printed",
                        "Line total": api_client.money(item.get("line_total")),
                    }
                    for item in line_items
                ]
                st.dataframe(pd.DataFrame(line_rows), width="stretch", hide_index=True)
            if any(val is not None for val in (matched_vendor, matched_po, matched_receipts)):
                st.markdown("**Vendor, PO & receipt comparison**")
                if matched_vendor is not None:
                    st.write(matched_vendor)
                if matched_po is not None:
                    st.write(matched_po)
                if matched_receipts is not None:
                    st.write(matched_receipts)
            if isinstance(existing_review, dict) and existing_review:
                st.markdown("**Latest review**")
                st.write(
                    f"**Decision:** {existing_review.get('outcome') or '-'} · "
                    f"**Reviewer:** {existing_review.get('reviewer') or '-'}"
                )
                if existing_review.get("comment"):
                    st.caption(f"Note: {existing_review['comment']}")


def _render_draft_email_card(email_draft: str) -> None:
    subject_part, body_part = _split_email_draft(email_draft)
    subject_html = (
        f"<div style='font-weight:700;color:#14213D;margin-bottom:6px;'>"
        f"Subject: {escape(subject_part)}</div>"
        if subject_part
        else ""
    )
    body_html = escape(body_part or "-").replace("\n", "<br/>")
    st.subheader("Draft email to vendor")
    st.markdown(
        "<div style='background:#F3F5F8;border:1px solid #E2E8F0;border-radius:12px;"
        "padding:14px 16px;color:#334155;font-size:0.9rem;line-height:1.5;margin-bottom:8px;'>"
        f"{subject_html}"
        f"<div>{body_html}</div>"
        "</div>"
        "<div style='color:#6B7785;font-size:0.82rem;'>Demo: nothing is actually sent</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Load Queue Data
# ---------------------------------------------------------------------------
try:
    with st.spinner(api_client.wait_text("Loading invoices...")):
        all_invoices = _load_all_invoices()
except ApiError as exc:
    st.header("Review Queue")
    labels.show_api_error(exc)
    st.stop()

pending_items = [item for item in all_invoices if item.get("status") == "NEEDS_REVIEW"]
all_queue_items = [
    item
    for item in all_invoices
    if item.get("decision") == "FLAG"
    or item.get("status") in ("NEEDS_REVIEW", "PAID_SCHEDULED", "REJECTED")
]
approved_items = [
    item
    for item in all_invoices
    if item.get("status") == "PAID_SCHEDULED"
    or (item.get("decision") == "FLAG" and item.get("status") == "PROCESSED")
]
rejected_items = [item for item in all_invoices if item.get("status") == "REJECTED"]

tab_map: dict[str, list[dict[str, Any]]] = {
    "All": all_queue_items,
    "Pending": pending_items,
    "Approved": approved_items,
    "Rejected": rejected_items,
}

# ---------------------------------------------------------------------------
# Header Row: Title + Caption (left) | Tab Pills with Counts (right)
# ---------------------------------------------------------------------------
head_left, head_right = st.columns([1.2, 1.3], vertical_alignment="center")
with head_left:
    st.header("Review Queue")
    pending_count = len(pending_items)
    noun = "invoice needs" if pending_count == 1 else "invoices need"
    st.caption(f"{pending_count} {noun} a decision from you")

with head_right:
    with st.container(key="review_tab_pills"):
        selected_tab = st.segmented_control(
            "Filter invoices",
            options=["All", "Pending", "Approved", "Rejected"],
            default="Pending",
            format_func=lambda tab_name: f"{tab_name} {len(tab_map[tab_name])}",
            label_visibility="collapsed",
            key="review_queue_tab",
        )

if not selected_tab or selected_tab not in tab_map:
    selected_tab = "Pending"

tab_items = tab_map[selected_tab]

# ---------------------------------------------------------------------------
# Full-Width Stacked Queue Table Card
# ---------------------------------------------------------------------------
with st.container(border=True):
    if not tab_items:
        if not st.session_state.pop("_review_just_acted", False):
            st.session_state.pop("review_action_feedback", None)
        st.session_state["_review_prev_tab"] = selected_tab
        st.session_state["_review_prev_invoice"] = None
        _render_action_feedback()
        st.info("Nothing here yet.")
        st.stop()

    id_options = [item["invoice_id"] for item in tab_items]
    sel_key = f"review_selected_invoice_id_{selected_tab}"
    current_sel = st.session_state.get(sel_key)
    if current_sel not in id_options:
        current_sel = id_options[0]

    _render_queue_table(tab_items, current_sel)

    labels_by_id = {
        item["invoice_id"]: (
            f"{item['invoice_id']} · {item.get('invoice_number') or '-'} · "
            f"{item.get('vendor_name') or 'Unknown vendor'} · {api_client.money(item.get('total'))}"
        )
        for item in tab_items
    }
    selected_id = st.selectbox(
        "Select an invoice to inspect",
        options=id_options,
        format_func=lambda inv_id: labels_by_id.get(inv_id, inv_id),
        key=sel_key,
    )

just_acted = st.session_state.pop("_review_just_acted", False)
prev_tab = st.session_state.get("_review_prev_tab")
prev_inv = st.session_state.get("_review_prev_invoice")

if not just_acted and (
    (prev_tab is not None and selected_tab != prev_tab)
    or (prev_inv is not None and selected_id != prev_inv)
):
    st.session_state.pop("review_action_feedback", None)

st.session_state["_review_prev_tab"] = selected_tab
st.session_state["_review_prev_invoice"] = selected_id

_render_action_feedback()

# ---------------------------------------------------------------------------
# Two Cards in One Row Below: Detail + Actions (Left) | Checks + Email (Right)
# ---------------------------------------------------------------------------
try:
    with st.spinner(api_client.wait_text("Loading invoice details...")):
        detail = api_client.get(selected_id)
except ApiError as exc:
    labels.show_api_error(exc)
else:
    decision_obj = detail.get("decision") or {}
    email_draft = (
        detail.get("email_draft")
        or detail.get("vendor_email_draft")
        or decision_obj.get("email_draft")
        or decision_obj.get("vendor_email_draft")
    )

    left_col, right_col = st.columns([1.22, 1.0], gap="large")
    with left_col:
        with st.container(border=True):
            _render_detail_and_actions_card(detail, selected_id)

    with right_col:
        with st.container(border=True):
            _render_checks_card(decision_obj.get("rule_results") or [])

        if email_draft and str(email_draft).strip():
            with st.container(border=True):
                _render_draft_email_card(str(email_draft))
