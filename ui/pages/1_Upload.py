"""Page 1: Upload and process single or demo supplier invoice PDFs."""

from __future__ import annotations

from collections import Counter
from html import escape
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

import api_client
from api_client import ApiError

DEMO_INVOICES_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "invoices"

DECISION_BADGE_STYLES: dict[str, tuple[str, str, str]] = {
    "AUTO_APPROVE": ("#ECFDF5", "#15803D", "#BBF7D0"),
    "FLAG": ("#FEF3C7", "#B45309", "#FDE68A"),
    "REJECT": ("#FEE2E2", "#B91C1C", "#FECACA"),
    "ERROR": ("#FEE2E2", "#B91C1C", "#FECACA"),
}

STATUS_TAG_STYLES: dict[str, tuple[str, str, str]] = {
    "PROCESSED": ("#ECFDF5", "#15803D", "#BBF7D0"),
    "PAID_SCHEDULED": ("#ECFDF5", "#15803D", "#BBF7D0"),
    "Payment scheduled (simulated)": ("#ECFDF5", "#15803D", "#BBF7D0"),
    "NEEDS_REVIEW": ("#FEF3C7", "#B45309", "#FDE68A"),
    "REJECTED": ("#FEE2E2", "#B91C1C", "#FECACA"),
    "PROCESSING_FAILED": ("#FEE2E2", "#B91C1C", "#FECACA"),
    "UPLOADED": ("#F1F5F9", "#334155", "#CBD5E1"),
}

PIPELINE_STEPS: tuple[str, ...] = (
    "Capture",
    "Extract",
    "Match",
    "Decide",
    "Approve and pay",
)


def _render_step_strip(completed: bool = False) -> None:
    parts: list[str] = []
    for idx, label in enumerate(PIPELINE_STEPS, start=1):
        if completed and idx <= 4:
            pill_bg, pill_fg, mark = "#DCFCE7", "#15803D", "✓"
            text_color = "#15803D"
        else:
            pill_bg, pill_fg, mark = "#1F6F5B", "#FFFFFF", str(idx)
            text_color = "#0F172A"
        parts.append(
            f"<div style='display:flex;align-items:center;gap:8px;white-space:nowrap;'>"
            f"<span style='background:{pill_bg};color:{pill_fg};width:24px;height:24px;"
            f"border-radius:999px;display:inline-flex;align-items:center;justify-content:center;"
            f"font-size:0.8rem;font-weight:700;'>{mark}</span>"
            f"<span style='color:{text_color};font-weight:600;font-size:0.95rem;'>{escape(label)}</span>"
            f"</div>"
        )
        if idx < len(PIPELINE_STEPS):
            parts.append("<span style='color:#94A3B8;font-weight:700;font-size:1rem;'>→</span>")

    strip_html = (
        "<div style='background:#FFFFFF;border:1px solid #E5E7EB;border-radius:12px;"
        "padding:12px 20px;margin:4px 0 12px 0;display:flex;align-items:center;"
        "justify-content:space-between;flex-wrap:wrap;gap:12px;"
        "box-shadow:0 1px 2px rgba(15,23,42,0.04);'>"
        + "".join(parts)
        + "</div>"
    )
    st.markdown(strip_html, unsafe_allow_html=True)


def _format_status(status: str | None) -> str:
    if status == "PAID_SCHEDULED":
        return "Payment scheduled (simulated)"
    return status or "-"


def _render_pill(label: str, palette: dict[str, tuple[str, str, str]]) -> str:
    bg, fg, border = palette.get(label, ("#F1F5F9", "#334155", "#E2E8F0"))
    return (
        f"<span style='background-color:{bg};color:{fg};border:1px solid {border};"
        f"padding:3px 10px;border-radius:999px;font-weight:700;font-size:0.82rem;"
        f"display:inline-block;white-space:nowrap;'>{escape(label)}</span>"
    )


def _render_decision_badge(decision: str | None) -> None:
    st.markdown(_render_pill(decision or "UNKNOWN", DECISION_BADGE_STYLES), unsafe_allow_html=True)


def _build_results_table_html(rows: list[dict[str, Any]]) -> str:
    header_cells = (
        "<th>file_name</th>"
        "<th>invoice_id</th>"
        "<th>decision</th>"
        "<th>status</th>"
        "<th>required_approver</th>"
        "<th>reasons</th>"
    )
    body_rows: list[str] = []
    for row in rows:
        dec = str(row.get("decision") or "-")
        stat = str(row.get("status") or "-")
        dec_badge = _render_pill(dec, DECISION_BADGE_STYLES) if dec != "-" else "-"
        stat_badge = _render_pill(stat, STATUS_TAG_STYLES) if stat != "-" else "-"
        body_rows.append(
            "<tr>"
            f"<td style='white-space:nowrap;font-weight:600;color:#0F172A;'>{escape(str(row.get('file_name') or '-'))}</td>"
            f"<td style='white-space:nowrap;font-family:monospace;color:#334155;'>{escape(str(row.get('invoice_id') or '-'))}</td>"
            f"<td>{dec_badge}</td>"
            f"<td>{stat_badge}</td>"
            f"<td style='white-space:nowrap;color:#334155;'>{escape(str(row.get('required_approver') or '-'))}</td>"
            f"<td style='white-space:normal;word-break:break-word;min-width:260px;color:#334155;line-height:1.4;'>"
            f"{escape(str(row.get('reasons') or '-'))}</td>"
            "</tr>"
        )

    return (
        "<div style='overflow-x:auto;width:100%;border:1px solid #E5E7EB;border-radius:10px;background:#FFFFFF;'>"
        "<table style='width:100%;border-collapse:collapse;font-size:0.9rem;text-align:left;'>"
        "<thead style='background:#F8FAFC;border-bottom:1px solid #E5E7EB;color:#475569;font-size:0.82rem;text-transform:uppercase;'>"
        f"<tr>{header_cells}</tr></thead>"
        "<tbody style='divide-y:1px solid #F1F5F9;'>"
        + "".join(
            r.replace("<tr>", "<tr style='border-bottom:1px solid #F1F5F9;'>")
            .replace("<td ", "<td style='padding:10px 12px;vertical-align:top;' ")
            .replace("<td>", "<td style='padding:10px 12px;vertical-align:top;'>")
            for r in body_rows
        )
        + "</tbody></table></div>"
    ).replace("<th>", "<th style='padding:10px 12px;white-space:nowrap;'>")


def _render_results_dataframe(rows: list[dict[str, Any]], placeholder: Any = None) -> None:
    html = _build_results_table_html(rows)
    target = placeholder if placeholder is not None else st
    target.markdown(html, unsafe_allow_html=True)


def _render_single_result(upload_res: dict[str, Any], proc_res: dict[str, Any]) -> None:
    with st.container(border=True):
        st.subheader(f"Result: {proc_res.get('invoice_id', '-')}")
        st.caption(f"File: {upload_res.get('file_name', '-')}")

        col1, col2, col3 = st.columns(3, gap="medium")
        with col1:
            st.markdown("**Decision**")
            _render_decision_badge(proc_res.get("decision"))
        with col2:
            st.markdown("**Status**")
            raw_status = str(proc_res.get("status") or "-")
            st.markdown(
                _render_pill(_format_status(raw_status), STATUS_TAG_STYLES),
                unsafe_allow_html=True,
            )
        with col3:
            st.markdown("**Required Approver**")
            st.write(proc_res.get("required_approver") or "None")

        st.markdown("**Reasons**")
        reasons = proc_res.get("reasons") or []
        if reasons:
            st.markdown("\n".join(f"- {reason}" for reason in reasons))
        else:
            st.success("No issues flagged by validation rules.")

        st.markdown("**Payment Schedule**")
        schedule = proc_res.get("payment_schedule")
        if not schedule:
            st.write("None (not scheduled).")
        else:
            sched_col1, sched_col2, sched_col3 = st.columns(3, gap="medium")
            sched_col1.metric("Invoice Due Date", schedule.get("invoice_due_date") or "-")
            sched_col2.metric("Recommended Pay Date (Simulated)", schedule.get("recommended_pay_date") or "-")
            sched_col3.metric("Statutory Deadline", schedule.get("statutory_deadline") or "Not set")
            for warning in schedule.get("warnings") or []:
                st.warning(warning)


def _render_bulk_summary_and_flags(rows: list[dict[str, Any]], failures: list[dict[str, str]]) -> None:
    counts = Counter(row["decision"] for row in rows)

    # E) Balanced centered 4-column Summary & Analytics Counters
    with st.container(border=True):
        st.markdown(
            "<h3 style='text-align:center;margin-bottom:0.6rem;'>Summary &amp; Analytics Counters</h3>",
            unsafe_allow_html=True,
        )
        c1, c2, c3, c4 = st.columns(4, gap="medium")
        cards = [
            (c1, "Processed Rows", len(rows), "Total PDFs run", "#F8FAFC", "#E2E8F0"),
            (c2, "AUTO_APPROVE", counts.get("AUTO_APPROVE", 0), "Passed all checks", "#ECFDF5", "#BBF7D0"),
            (c3, "FLAG", counts.get("FLAG", 0), "Needs human review", "#FFFBEB", "#FDE68A"),
            (c4, "REJECT", counts.get("REJECT", 0), "Hard-stop failures", "#FEF2F2", "#FECACA"),
        ]
        for col, label, value, caption, bg, border in cards:
            with col:
                with st.container(border=True):
                    st.markdown("<div class='ap-kpi-card'></div>", unsafe_allow_html=True)
                    st.metric(label, value)
                    st.markdown(
                        f"<div style='background:{bg};border:1px solid {border};border-radius:8px;"
                        f"padding:4px 8px;color:#334155;font-size:0.82rem;font-weight:600;text-align:center;'>"
                        f"{escape(caption)}</div>",
                        unsafe_allow_html=True,
                    )

        if failures:
            st.error(f"{len(failures)} invoice(s) failed during bulk processing.")
            st.dataframe(pd.DataFrame(failures), width="stretch", hide_index=True)
        elif rows:
            st.success(f"Finished processing {len(rows)} demo invoice(s) with no API errors.")

    # F) Review Queue & Flags Preview Card
    flagged_or_rejected = [r for r in rows if r.get("decision") in ("FLAG", "REJECT")]
    if flagged_or_rejected:
        with st.container(border=True):
            st.markdown(
                "<h3 style='text-align:center;margin-bottom:0.25rem;'>Review Queue &amp; Flags</h3>",
                unsafe_allow_html=True,
            )
            st.markdown(
                "<p style='text-align:center;color:#64748B;font-size:0.9rem;margin-bottom:0.9rem;'>"
                "Invoices requiring attention or rejected during this batch</p>",
                unsafe_allow_html=True,
            )

            for item in flagged_or_rejected:
                dec = str(item.get("decision") or "-")
                stat = str(item.get("status") or "-")
                dec_badge = _render_pill(dec, DECISION_BADGE_STYLES)
                stat_badge = _render_pill(stat, STATUS_TAG_STYLES)
                st.markdown(
                    f"<div style='border:1px solid #E5E7EB;border-radius:10px;padding:10px 14px;"
                    f"margin-bottom:8px;background:#FAFAFA;display:flex;align-items:center;"
                    f"justify-content:space-between;flex-wrap:wrap;gap:10px;'>"
                    f"<div><strong>{escape(str(item.get('invoice_id', '-')))}</strong> "
                    f"<span style='color:#64748B;'>({escape(str(item.get('file_name', '-')))})</span><br/>"
                    f"<span style='color:#334155;font-size:0.88rem;'>{escape(str(item.get('reasons', '-')))}</span></div>"
                    f"<div style='display:flex;gap:8px;align-items:center;'>{dec_badge}{stat_badge}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

            try:
                st.page_link("pages/2_Review_Queue.py", label="Open Full Review Queue →", icon="🧐")
            except Exception:
                st.caption("Open Review Queue in the left sidebar to approve or reject flagged invoices.")


# ---------------------------------------------------------------------------
# A) Page Header & Progress Steps
# ---------------------------------------------------------------------------
has_processed = bool(st.session_state.get("bulk_demo_results") or st.session_state.get("last_single_result"))
st.header("Upload & Process Invoices")
st.caption("Upload supplier PDFs or run the synthetic demo invoice batch through the backend.")
_render_step_strip(completed=has_processed)

# ---------------------------------------------------------------------------
# B) Single Invoice Upload Card
# ---------------------------------------------------------------------------
with st.container(border=True):
    st.subheader("A) Single Invoice Upload")

    uploaded_file = st.file_uploader(
        "Choose an invoice PDF",
        type=["pdf"],
        accept_multiple_files=False,
        key="single_pdf_uploader",
    )

    if st.button("Upload and process", type="primary", disabled=(uploaded_file is None)):
        if uploaded_file is not None:
            try:
                with st.spinner(f"Uploading and processing {uploaded_file.name}..."):
                    upload_res = api_client.upload(uploaded_file.name, uploaded_file.getvalue())
                    proc_res = api_client.process(upload_res["invoice_id"])
                st.session_state["last_single_result"] = {
                    "upload": upload_res,
                    "process": proc_res,
                }
            except ApiError as exc:
                st.error(api_client.friendly_error(exc))

single_saved = st.session_state.get("last_single_result")
if single_saved:
    _render_single_result(single_saved["upload"], single_saved["process"])

# ---------------------------------------------------------------------------
# C) Demo Dataset Bulk Runner Card
# ---------------------------------------------------------------------------
with st.container(border=True):
    st.subheader("B) Demo Dataset Bulk Runner")

    existing_total = 0
    list_check_error: str | None = None
    try:
        with st.spinner("Checking existing invoices..."):
            existing = api_client.list(page=1, page_size=1)
        existing_total = int(existing.get("total_items") or 0)
    except ApiError as exc:
        list_check_error = api_client.friendly_error(exc)

    if list_check_error:
        st.warning(list_check_error)

    confirm_duplicates = True
    if existing_total > 0:
        st.warning(
            f"There are already {existing_total} invoice(s) in the system. "
            "Running the demo batch again creates duplicate uploads that will trigger REJECT (DUPLICATE_EXACT)."
        )
        confirm_duplicates = st.checkbox("I understand", key="bulk_confirm_duplicates")

    run_bulk = st.button(
        "Process all demo invoices",
        type="primary",
        disabled=(existing_total > 0 and not confirm_duplicates),
    )

# ---------------------------------------------------------------------------
# D) Invoice Data Table & E/F) Summary + Review Queue Cards
# ---------------------------------------------------------------------------
if run_bulk:
    demo_paths = sorted(DEMO_INVOICES_DIR.glob("invoice_*.pdf"))
    if not demo_paths:
        st.warning("No demo PDFs found in data/invoices/.")
    else:
        total_files = len(demo_paths)
        rows: list[dict[str, Any]] = []
        failures: list[dict[str, str]] = []

        with st.container(border=True):
            st.subheader("Invoice Data Table")
            progress_bar = st.progress(0, text="Starting demo invoice batch...")
            table_placeholder = st.empty()

            with st.spinner("Uploading and processing demo invoices..."):
                for idx, pdf_path in enumerate(demo_paths, start=1):
                    try:
                        pdf_bytes = pdf_path.read_bytes()
                        up_res = api_client.upload(pdf_path.name, pdf_bytes)
                        proc_res = api_client.process(up_res["invoice_id"])
                        rows.append(
                            {
                                "file_name": pdf_path.name,
                                "invoice_id": proc_res.get("invoice_id") or up_res.get("invoice_id") or "-",
                                "decision": proc_res.get("decision") or "-",
                                "status": _format_status(proc_res.get("status")),
                                "required_approver": proc_res.get("required_approver") or "-",
                                "reasons": "; ".join(proc_res.get("reasons") or []) or "-",
                            }
                        )
                    except ApiError as exc:
                        friendly_msg = api_client.friendly_error(exc)
                        failures.append(
                            {
                                "file_name": pdf_path.name,
                                "code": exc.code,
                                "detail": friendly_msg,
                            }
                        )
                        rows.append(
                            {
                                "file_name": pdf_path.name,
                                "invoice_id": "-",
                                "decision": "ERROR",
                                "status": exc.code,
                                "required_approver": "-",
                                "reasons": friendly_msg,
                            }
                        )
                    except OSError as exc:
                        failures.append(
                            {
                                "file_name": pdf_path.name,
                                "code": "FILE_ERROR",
                                "detail": str(exc),
                            }
                        )
                        rows.append(
                            {
                                "file_name": pdf_path.name,
                                "invoice_id": "-",
                                "decision": "ERROR",
                                "status": "FILE_ERROR",
                                "required_approver": "-",
                                "reasons": str(exc),
                            }
                        )

                    progress_bar.progress(idx / total_files, text=f"Processed {pdf_path.name} ({idx}/{total_files})")
                    _render_results_dataframe(rows, placeholder=table_placeholder)

        st.session_state["bulk_demo_results"] = rows
        st.session_state["bulk_demo_errors"] = failures
        _render_bulk_summary_and_flags(rows, failures)
else:
    saved_rows = st.session_state.get("bulk_demo_results")
    saved_failures = st.session_state.get("bulk_demo_errors", [])
    if saved_rows:
        with st.container(border=True):
            st.subheader("Invoice Data Table")
            _render_results_dataframe(saved_rows)
        _render_bulk_summary_and_flags(saved_rows, saved_failures)
