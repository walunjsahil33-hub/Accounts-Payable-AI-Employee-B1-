"""Plain-English labels and error messages for finance viewers."""

from __future__ import annotations

from typing import Any

LABELS: dict[str, str] = {
    "AUTO_APPROVE": "Auto-approved",
    "FLAG": "Needs review",
    "REJECT": "Rejected",
    "UPLOADED": "Received",
    "PROCESSING": "Being checked",
    "NEEDS_REVIEW": "Needs review",
    "PROCESSED": "Payment scheduled",
    "REJECTED": "Rejected",
    "PAID_SCHEDULED": "Payment scheduled",
    "PROCESSING_FAILED": "Failed",
    "LOW_CONFIDENCE": "Low reading confidence",
    "VENDOR_UNKNOWN": "Unknown vendor",
    "GSTIN_FORMAT": "Invalid GSTIN",
    "DUPLICATE_EXACT": "Exact duplicate",
    "DUPLICATE_POSSIBLE": "Possible duplicate",
    "PO_MISSING": "Purchase order not found",
    "PRICE_MISMATCH": "Price above PO",
    "QTY_OVER_RECEIVED": "Billed more than received",
    "MATHS_ERROR": "Totals do not add up",
    "BANK_CHANGED": "Bank details changed",
}

APPROVER_LABELS: dict[str, str] = {
    "AP_EXECUTIVE": "AP Executive",
    "FINANCE_MANAGER": "Finance Manager",
    "FINANCE_HEAD": "Finance Head",
}


def label(code: str | None) -> str:
    """Return a friendly label for a decision, status, or rule code."""
    if not code:
        return "-"
    return LABELS.get(code, code)


def approver_label(code: str | None) -> str:
    """Return a readable approver role name."""
    if not code:
        return "None"
    return APPROVER_LABELS.get(code, code)


def is_wakeup_error(exc: Any) -> bool:
    """Return True when an error indicates the remote backend is waking up or unreachable."""
    status_code = getattr(exc, "status_code", None)
    code = str(getattr(exc, "code", "") or "")
    return status_code in (502, 503, 504) or code in (
        "CONNECTION_ERROR",
        "TIMEOUT",
        "DATABASE_UNAVAILABLE",
    )


def friendly_ui_error(exc: Any) -> str:
    """Translate ApiError exceptions into plain messages without technical jargon."""
    status_code = getattr(exc, "status_code", None)
    code = str(getattr(exc, "code", "") or "")
    detail = str(getattr(exc, "detail", "") or "")

    if is_wakeup_error(exc):
        return "The service is waking up, this can take up to a minute. Please try again in a moment."
    if status_code == 415 or code in ("UNSUPPORTED_MEDIA_TYPE", "INVALID_PDF"):
        return "Please upload a valid PDF file."
    if status_code == 404 or code == "NOT_FOUND":
        return "Invoice not found. Please check the invoice number or ID and try again."
    if status_code == 409 or code == "INVALID_STATE":
        return "This invoice cannot be updated in its current state."
    return detail or "Something went wrong. Please try again."


def show_api_error(exc: Any) -> None:
    """Show a calm wake-up info banner for sleeping servers, or an error otherwise."""
    import streamlit as st

    msg = friendly_ui_error(exc)
    if is_wakeup_error(exc):
        st.info(msg)
    else:
        st.error(msg)

