"""Page 1: Upload and process single or demo supplier invoice PDFs."""

from __future__ import annotations

import base64
from collections import Counter
from html import escape
from pathlib import Path
from typing import Any

import streamlit as st

import api_client
from api_client import ApiError
import labels
import theme

theme.apply_theme()

UI_DIR = Path(__file__).resolve().parent.parent
HERO_SVG_PATH = UI_DIR / "assets" / "hero_invoice.svg"
DEMO_INVOICES_DIR = UI_DIR.parent / "data" / "invoices"

UPLOAD_PAGE_CSS = """
<span class="ap-css-hook"></span>
<style>
/* Hero gradient banner */
div[class*="st-key-hero_banner"] {
    background: linear-gradient(135deg, #0F4C3F 0%, #1F8A70 55%, #17A2B8 100%) !important;
    border-radius: 22px !important;
    padding: 24px 28px !important;
    box-shadow: 0 10px 26px rgba(15, 76, 63, 0.18) !important;
    border: none !important;
    margin: 0 !important;
    box-sizing: border-box !important;
}
div[class*="st-key-hero_banner"] p,
div[class*="st-key-hero_banner"] span,
div[class*="st-key-hero_banner"] label {
    color: #FFFFFF !important;
}
/* Sample invoices card: dark checkbox label & clear enabled/disabled button states */
div[class*="st-key-sample_invoices_card"] [data-testid="stCheckbox"] label,
div[class*="st-key-sample_invoices_card"] [data-testid="stCheckbox"] label p,
div[class*="st-key-sample_invoices_card"] [data-testid="stCheckbox"] label span {
    color: #14213D !important;
    font-weight: 600 !important;
}
div[class*="st-key-bulk_process_demo"] button:not(:disabled) {
    background: linear-gradient(135deg, #F5BE55 0%, #E8920F 100%) !important;
    color: #14213D !important;
    border: none !important;
    border-radius: 12px !important;
    font-weight: 800 !important;
    box-shadow: 0 6px 14px rgba(232, 146, 15, 0.25) !important;
}
div[class*="st-key-bulk_process_demo"] button:not(:disabled):hover {
    filter: brightness(1.04);
}
div[class*="st-key-bulk_process_demo"] button:disabled {
    background: #E5E7EB !important;
    background-image: none !important;
    color: #6B7280 !important;
    border: 1px solid #D1D5DB !important;
    border-radius: 12px !important;
    font-weight: 700 !important;
    box-shadow: none !important;
    opacity: 1 !important;
    cursor: not-allowed !important;
}
/* Dashed green uploader dropzone */
div[class*="st-key-upload_invoice_card"] [data-testid="stFileUploaderDropzone"] {
    border: 2px dashed #7BC0AE !important;
    background-color: #F0F9F6 !important;
    border-radius: 14px !important;
    padding: 20px 16px !important;
}
div[class*="st-key-upload_invoice_card"] [data-testid="stFileUploaderDropzone"]:hover {
    border-color: #1F6F5B !important;
    background-color: #E6F5F0 !important;
}
</style>
"""

st.markdown(UPLOAD_PAGE_CSS, unsafe_allow_html=True)

DECISION_PILL_KIND: dict[str, str] = {
    "AUTO_APPROVE": "ok",
    "FLAG": "warn",
    "REJECT": "bad",
    "ERROR": "bad",
}

STATUS_PILL_KIND: dict[str, str] = {
    "PROCESSED": "ok",
    "PAID_SCHEDULED": "ok",
    "NEEDS_REVIEW": "warn",
    "REJECTED": "bad",
    "PROCESSING_FAILED": "bad",
    "UPLOADED": "info",
    "PROCESSING": "info",
}

STEP_ITEMS: tuple[tuple[int, str, str], ...] = (
    (1, "Capture", "green"),
    (2, "Extract", "teal"),
    (3, "Match", "purple"),
    (4, "Decide", "amber"),
    (5, "Approve and pay", "red"),
)


def _svg_data_uri(svg_path: Path) -> str:
    if not svg_path.exists():
        return ""
    encoded = base64.b64encode(svg_path.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def _build_results_table_html(rows: list[dict[str, Any]]) -> str:
    body_rows: list[str] = []
    for row in rows:
        raw_dec = str(row.get("decision") or "-")
        raw_stat = str(row.get("status") or "-")
        dec_text = "Error" if raw_dec == "ERROR" else labels.label(raw_dec)
        stat_text = labels.label(raw_stat)
        dec_badge = (
            theme.pill(dec_text, DECISION_PILL_KIND.get(raw_dec, "info"))
            if raw_dec != "-"
            else "-"
        )
        stat_badge = (
            theme.pill(stat_text, STATUS_PILL_KIND.get(raw_stat, "info"))
            if raw_stat != "-"
            else "-"
        )
        approver = labels.approver_label(row.get("required_approver"))
        body_rows.append(
            "<tr style='border-bottom:1px solid #F1F5F9;'>"
            f"<td style='padding:10px 12px;white-space:nowrap;font-weight:700;color:#14213D;'>{escape(str(row.get('invoice_id') or '-'))}</td>"
            f"<td style='padding:10px 12px;'>{dec_badge}</td>"
            f"<td style='padding:10px 12px;'>{stat_badge}</td>"
            f"<td style='padding:10px 12px;white-space:nowrap;color:#14213D;'>{escape(approver)}</td>"
            f"<td style='padding:10px 12px;white-space:normal;word-break:break-word;min-width:260px;color:#334155;line-height:1.4;'>"
            f"{escape(str(row.get('reasons') or '-'))}</td>"
            "</tr>"
        )

    return (
        "<div style='max-height:360px;overflow-y:auto;overflow-x:auto;width:100%;"
        "border:1px solid #E6E3DA;border-radius:12px;background:#FFFFFF;'>"
        "<table style='width:100%;border-collapse:collapse;font-size:0.9rem;text-align:left;'>"
        "<thead style='position:sticky;top:0;z-index:1;background:#F8FAFC;border-bottom:1px solid #E6E3DA;"
        "color:#6B7785;font-size:0.82rem;text-transform:uppercase;'>"
        "<tr>"
        "<th style='padding:10px 12px;white-space:nowrap;'>Invoice</th>"
        "<th style='padding:10px 12px;white-space:nowrap;'>Decision</th>"
        "<th style='padding:10px 12px;white-space:nowrap;'>Status</th>"
        "<th style='padding:10px 12px;white-space:nowrap;'>Approver</th>"
        "<th style='padding:10px 12px;white-space:nowrap;'>Notes</th>"
        "</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table></div>"
    )


def _render_single_result(proc_res: dict[str, Any]) -> None:
    raw_dec = str(proc_res.get("decision") or "-")
    raw_stat = str(proc_res.get("status") or "-")

    st.divider()
    st.markdown(f"**Result: {escape(str(proc_res.get('invoice_id', '-')))}**")
    c1, c2, c3 = st.columns(3, gap="small")
    with c1:
        st.caption("Decision")
        st.markdown(
            theme.pill(labels.label(raw_dec), DECISION_PILL_KIND.get(raw_dec, "info")),
            unsafe_allow_html=True,
        )
    with c2:
        st.caption("Status")
        st.markdown(
            theme.pill(labels.label(raw_stat), STATUS_PILL_KIND.get(raw_stat, "info")),
            unsafe_allow_html=True,
        )
    with c3:
        st.caption("Approver")
        st.write(labels.approver_label(proc_res.get("required_approver")))

    reasons = proc_res.get("reasons") or []
    if reasons:
        st.markdown("\n".join(f"- {reason}" for reason in reasons))
    else:
        st.success("All checks passed.")

    schedule = proc_res.get("payment_schedule")
    if schedule:
        s1, s2 = st.columns(2, gap="small")
        s1.caption(f"Due date: {schedule.get('invoice_due_date') or '-'}")
        s2.caption(f"Suggested pay date: {schedule.get('recommended_pay_date') or '-'}")
        for warning in schedule.get("warnings") or []:
            st.warning(warning)


def _render_kpi_row(rows: list[dict[str, Any]]) -> None:
    counts = Counter(row["decision"] for row in rows)
    theme.kpi_cards_row(
        [
            ("Processed", len(rows), "Total invoices", "navy"),
            ("Auto-approved", counts.get("AUTO_APPROVE", 0), "Passed all checks", "green"),
            ("Needs review", counts.get("FLAG", 0), "Waiting for a person", "amber"),
            ("Rejected", counts.get("REJECT", 0), "Stopped by checks", "red"),
        ]
    )


def _render_attention_table(rows: list[dict[str, Any]]) -> None:
    flagged_or_rejected = [r for r in rows if r.get("decision") in ("FLAG", "REJECT")]
    if not flagged_or_rejected:
        st.caption("No invoices need attention yet.")
        return

    shown_items = flagged_or_rejected[:5]
    table_rows: list[str] = []
    for item in shown_items:
        raw_dec = str(item.get("decision") or "-")
        raw_stat = str(item.get("status") or "-")
        pill_html = theme.pill(
            labels.label(raw_stat if raw_stat != "-" else raw_dec),
            DECISION_PILL_KIND.get(raw_dec, "info"),
        )
        inv_label = str(item.get("invoice_number") or item.get("invoice_id") or "-")
        reason_text = str(item.get("reasons") or "-")
        table_rows.append(
            "<tr style='border-bottom:1px solid #F1F5F9;'>"
            f"<td style='padding:9px 8px;white-space:nowrap;font-weight:700;color:#14213D;'>{escape(inv_label)}</td>"
            f"<td style='padding:9px 8px;white-space:normal;word-break:break-word;color:#334155;'>{escape(reason_text)}</td>"
            f"<td style='padding:9px 8px;text-align:right;'>{pill_html}</td>"
            "</tr>"
        )

    html = (
        "<div style='overflow-x:auto;width:100%;'>"
        "<table style='width:100%;border-collapse:collapse;font-size:0.9rem;text-align:left;'>"
        "<thead style='border-bottom:1px solid #E6E3DA;color:#6B7785;font-size:0.82rem;'>"
        "<tr>"
        "<th style='padding:6px 8px;font-weight:600;'>Invoice</th>"
        "<th style='padding:6px 8px;font-weight:600;'>Reason</th>"
        "<th style='padding:6px 8px;'></th>"
        "</tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody>"
        "</table></div>"
    )
    st.markdown(html, unsafe_allow_html=True)

    try:
        st.page_link("pages/2_Review_Queue.py", label="Open Review Queue", icon=":material/fact_check:")
    except Exception:
        st.caption("Open Review Queue from the sidebar to review these invoices.")


# ---------------------------------------------------------------------------
# Hero Banner (Headline, Plain Sentence, Illustration Only)
# ---------------------------------------------------------------------------
with st.container(key="hero_banner"):
    hero_left, hero_right = st.columns([1.45, 1], vertical_alignment="center")
    with hero_left:
        st.markdown(
            "<h2 style='color:#FFFFFF !important;font-size:clamp(1.55rem,2.4vw,2.1rem) !important;"
            "line-height:1.2 !important;margin:0 0 10px 0 !important;'>"
            "Invoices checked in seconds, with every decision explained</h2>"
            "<p style='color:rgba(255,255,255,0.92);font-size:1rem;line-height:1.5;margin:0;'>"
            "Drop a supplier invoice. Every field is read, checked against your records, "
            "and only exceptions come to you.</p>",
            unsafe_allow_html=True,
        )

    with hero_right:
        hero_uri = _svg_data_uri(HERO_SVG_PATH)
        if hero_uri:
            st.markdown(
                f"<div style='display:flex;justify-content:center;align-items:center;'>"
                f"<img src='{hero_uri}' alt='Invoice validation flow' style='max-width:270px;width:100%;height:auto;'/>"
                f"</div>",
                unsafe_allow_html=True,
            )

# ---------------------------------------------------------------------------
# Sample Invoices Card (Separated White Card)
# ---------------------------------------------------------------------------
existing_total = 0
list_check_error: Any = None
try:
    with st.spinner(api_client.wait_text("Checking loaded invoices...")):
        existing = api_client.list(page=1, page_size=1)
    existing_total = int(existing.get("total_items") or 0)
except ApiError as exc:
    list_check_error = exc

with st.container(border=True, key="sample_invoices_card"):
    st.subheader("Sample invoices")
    st.caption("Process all 40 sample invoices in one batch to populate the queue and dashboard.")

    if list_check_error is not None:
        if labels.is_wakeup_error(list_check_error):
            st.info(labels.friendly_ui_error(list_check_error))
        else:
            st.warning(labels.friendly_ui_error(list_check_error))

    confirm_duplicates = True
    if existing_total > 0:
        st.markdown(
            "<div style='background-color:#FFF8E6;border-left:4px solid #F2A93B;border-radius:10px;"
            "padding:12px 14px;color:#6B4A00;font-size:0.93rem;font-weight:600;line-height:1.45;'>"
            f"{existing_total} invoice(s) are already loaded. "
            "Running this batch again will create duplicate invoices that will be rejected."
            "</div>",
            unsafe_allow_html=True,
        )
        confirm_duplicates = st.checkbox("I understand", key="bulk_confirm_duplicates")

    run_bulk = st.button(
        "Process all demo invoices",
        key="bulk_process_demo",
        disabled=(existing_total > 0 and not confirm_duplicates),
    )

# ---------------------------------------------------------------------------
# 5 Step Cards Row
# ---------------------------------------------------------------------------
theme.step_cards_row(STEP_ITEMS)

# ---------------------------------------------------------------------------
# Run Bulk Processing (when clicked) or load saved rows
# ---------------------------------------------------------------------------
if run_bulk:
    kpi_slot = st.empty()
    progress_slot = st.empty()
    demo_paths = sorted(DEMO_INVOICES_DIR.glob("invoice_*.pdf"))
    if not demo_paths:
        st.warning("No sample invoice PDFs were found.")
        rows: list[dict[str, Any]] = st.session_state.get("bulk_demo_results") or []
        failures: list[dict[str, str]] = st.session_state.get("bulk_demo_errors") or []
        with kpi_slot.container():
            _render_kpi_row(rows)
    else:
        total_files = len(demo_paths)
        rows = []
        failures = []
        progress_bar = progress_slot.progress(0, text="Starting invoice batch...")

        with st.spinner(api_client.wait_text("Reading and checking sample invoices...")):
            for idx, pdf_path in enumerate(demo_paths, start=1):
                try:
                    pdf_bytes = pdf_path.read_bytes()
                    up_res = api_client.upload(pdf_path.name, pdf_bytes)
                    proc_res = api_client.process(up_res["invoice_id"])
                    rows.append(
                        {
                            "invoice_id": proc_res.get("invoice_id") or up_res.get("invoice_id") or "-",
                            "decision": proc_res.get("decision") or "-",
                            "status": proc_res.get("status") or "-",
                            "required_approver": proc_res.get("required_approver"),
                            "reasons": "; ".join(proc_res.get("reasons") or []) or "-",
                        }
                    )
                except ApiError as exc:
                    friendly_msg = labels.friendly_ui_error(exc)
                    failures.append({"invoice_label": pdf_path.stem, "detail": friendly_msg})
                    rows.append(
                        {
                            "invoice_id": pdf_path.stem,
                            "decision": "ERROR",
                            "status": "PROCESSING_FAILED",
                            "required_approver": None,
                            "reasons": friendly_msg,
                        }
                    )
                except OSError as exc:
                    failures.append({"invoice_label": pdf_path.stem, "detail": str(exc)})
                    rows.append(
                        {
                            "invoice_id": pdf_path.stem,
                            "decision": "ERROR",
                            "status": "PROCESSING_FAILED",
                            "required_approver": None,
                            "reasons": str(exc),
                        }
                    )

                progress_bar.progress(idx / total_files, text=f"Processed {idx} of {total_files} invoices")
                with kpi_slot.container():
                    _render_kpi_row(rows)

        st.session_state["bulk_demo_results"] = rows
        st.session_state["bulk_demo_errors"] = failures
else:
    rows = st.session_state.get("bulk_demo_results") or []
    failures = st.session_state.get("bulk_demo_errors") or []
    _render_kpi_row(rows)

if failures:
    st.error(f"{len(failures)} invoice(s) could not be processed.")
    for fail in failures:
        st.caption(f"- {fail.get('invoice_label', '-')}: {fail.get('detail', '-')}")

# ---------------------------------------------------------------------------
# Two Cards Side by Side: Upload an invoice | Needs your attention
# ---------------------------------------------------------------------------
with st.container(key="upload_bottom_row"):
    left_card_col, right_card_col = st.columns(2, gap="small")

    with left_card_col:
        with st.container(border=True, key="upload_invoice_card"):
            st.subheader("Upload an invoice")
            uploaded_file = st.file_uploader(
                "Drag a PDF here, or click to choose",
                type=["pdf"],
                accept_multiple_files=False,
                key="single_pdf_uploader",
            )
            if st.button("Upload and process", type="primary", disabled=(uploaded_file is None)):
                if uploaded_file is not None:
                    try:
                        with st.spinner(api_client.wait_text("Reading and checking invoice...")):
                            upload_res = api_client.upload(uploaded_file.name, uploaded_file.getvalue())
                            proc_res = api_client.process(upload_res["invoice_id"])
                        st.session_state["last_single_result"] = {"process": proc_res}
                    except ApiError as exc:
                        labels.show_api_error(exc)

            single_saved = st.session_state.get("last_single_result")
            if single_saved:
                _render_single_result(single_saved["process"])

    with right_card_col:
        with st.container(border=True):
            st.subheader("Needs your attention")
            _render_attention_table(rows)

# ---------------------------------------------------------------------------
# Full Result Table inside Expander
# ---------------------------------------------------------------------------
if rows:
    with st.expander("See all processed invoices", expanded=False):
        st.markdown(_build_results_table_html(rows), unsafe_allow_html=True)
