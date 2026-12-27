"""In-memory mock backend matching docs/API_CONTRACTS.md for UI development."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import math
from pathlib import Path
import re
from typing import Any, Optional
import uuid

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GROUND_TRUTH_PATH = PROJECT_ROOT / "data" / "ground_truth.json"

MONEY_QUANT = Decimal("0.01")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
DEMO_FILENAME_RE = re.compile(r"^invoice_(\d{4})\.pdf$", re.IGNORECASE)

CANONICAL_RULE_CODES: tuple[str, ...] = (
    "LOW_CONFIDENCE",
    "VENDOR_UNKNOWN",
    "GSTIN_FORMAT",
    "DUPLICATE_EXACT",
    "DUPLICATE_POSSIBLE",
    "PO_MISSING",
    "PRICE_MISMATCH",
    "QTY_OVER_RECEIVED",
    "MATHS_ERROR",
    "BANK_CHANGED",
)

VALID_REVIEW_OUTCOMES = frozenset({"APPROVE", "REJECT", "REQUEST_CORRECTION"})
VALID_EMAIL_TYPES = frozenset({"APPROVAL_NOTIFICATION", "CORRECTION_REQUEST", "PAYMENT_SCHEDULED"})


class ApiError(Exception):
    """Error matching the backend {detail, code} error envelope."""

    def __init__(self, detail: str, code: str = "API_ERROR", status_code: int = 400) -> None:
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


_STATE: dict[str, Any] = {
    "invoices": {},
    "order": [],
    "audit_seq": 0,
    "review_seq": 0,
    "audit": {},
}


def reset_state() -> None:
    """Clear all in-memory mock invoices, reviews, and audit events."""
    _STATE["invoices"].clear()
    _STATE["order"].clear()
    _STATE["audit_seq"] = 0
    _STATE["review_seq"] = 0
    _STATE["audit"].clear()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _to_decimal(value: Optional[str]) -> Optional[Decimal]:
    if value is None:
        return None
    cleaned = str(value).strip()
    if not cleaned:
        return None
    try:
        return Decimal(cleaned).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None


def _fmt_money(amount: Decimal) -> str:
    return str(amount.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP))


def _load_ground_truth() -> dict[str, Any]:
    if not GROUND_TRUTH_PATH.exists():
        return {}
    return json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))


def _count_vendors() -> int:
    gt = _load_ground_truth()
    if not gt:
        return 0
    registered = {
        (entry.get("expected_extraction") or {}).get("vendor_name")
        for entry in gt.values()
        if "VENDOR_UNKNOWN" not in (entry.get("expected_codes") or [])
    }
    registered.discard(None)
    return len(registered)


def _append_audit(invoice_id: str, event_type: str, actor: str, details: dict[str, Any]) -> None:
    _STATE["audit_seq"] += 1
    event = {
        "audit_id": _STATE["audit_seq"],
        "event_type": event_type,
        "actor": actor,
        "details": deepcopy(details),
        "created_at": _now_iso(),
    }
    _STATE["audit"].setdefault(invoice_id, []).append(event)


def _next_invoice_id(safe_name: str) -> str:
    match = DEMO_FILENAME_RE.match(safe_name)
    if match:
        base_id = f"INV-DEMO-{match.group(1)}"
        if base_id not in _STATE["invoices"]:
            return base_id
        suffix = 2
        while f"{base_id}-{suffix}" in _STATE["invoices"]:
            suffix += 1
        return f"{base_id}-{suffix}"
    return f"INV-{uuid.uuid4().hex[:12].upper()}"


def _failure_message(code: str, gt_entry: dict[str, Any], extraction: dict[str, Any]) -> str:
    vendor = extraction.get("vendor_name") or "the supplier"
    gstin = extraction.get("vendor_gstin") or "missing"
    inv_no = extraction.get("invoice_number") or "missing"
    dup_of = gt_entry.get("duplicate_of")

    if code == "LOW_CONFIDENCE":
        return "One or more required invoice fields are missing or have low extraction confidence."
    if code == "VENDOR_UNKNOWN":
        return f"Vendor '{vendor}' is not in the registered vendor master list."
    if code == "GSTIN_FORMAT":
        return f"Vendor GSTIN '{gstin}' does not match the 15-character GSTIN format."
    if code == "DUPLICATE_EXACT":
        ref = f" (matches {dup_of})" if dup_of else ""
        return f"Exact duplicate invoice detected for {vendor} with invoice number '{inv_no}'{ref}."
    if code == "DUPLICATE_POSSIBLE":
        ref = f" (possible match with {dup_of})" if dup_of else ""
        return f"Possible duplicate invoice: same vendor, date, and total as an earlier invoice{ref}."
    if code == "PO_MISSING":
        return "Referenced purchase order is missing or could not be matched to this vendor."
    if code == "PRICE_MISMATCH":
        unit_price = None
        if extraction.get("line_items"):
            unit_price = extraction["line_items"][0].get("unit_price")
        price_note = f" (billed unit price Rs {unit_price})" if unit_price else ""
        return f"Invoice unit price exceeds the allowed 2.00% PO price variance tolerance{price_note}."
    if code == "QTY_OVER_RECEIVED":
        return "Invoiced quantity exceeds the accepted goods-receipt quantity for the PO line."
    if code == "MATHS_ERROR":
        sub = _to_decimal(extraction.get("subtotal"))
        tax = _to_decimal(extraction.get("tax_amount"))
        tot = _to_decimal(extraction.get("total"))
        if sub is not None and tax is not None and tot is not None:
            expected_tot = _fmt_money(sub + tax)
            return (
                f"Invoice total {_fmt_money(tot)} does not reconcile with "
                f"subtotal + tax ({expected_tot})."
            )
        return "Invoice line totals, subtotal, tax, and grand total do not reconcile."
    if code == "BANK_CHANGED":
        last4 = extraction.get("bank_account_last4") or "unknown"
        return f"Invoice bank account suffix ({last4}) differs from the registered vendor record."
    return f"Validation rule {code} failed."


def _pass_message(code: str) -> str:
    messages = {
        "LOW_CONFIDENCE": "Required extracted fields are present and grounded.",
        "VENDOR_UNKNOWN": "Vendor matched against registered vendor records.",
        "GSTIN_FORMAT": "Vendor GSTIN passes 15-character format validation.",
        "DUPLICATE_EXACT": "No exact duplicate invoice number found for this vendor.",
        "DUPLICATE_POSSIBLE": "No probable duplicate detected by vendor, date, and total.",
        "PO_MISSING": "Referenced purchase order found for this vendor.",
        "PRICE_MISMATCH": "Invoice unit prices are within the 2.00% PO tolerance.",
        "QTY_OVER_RECEIVED": "Invoiced quantities do not exceed accepted receipt quantities.",
        "MATHS_ERROR": "Invoice subtotal, tax, and grand total reconcile accurately.",
        "BANK_CHANGED": "Invoice bank account last-four matches the registered vendor.",
    }
    return messages.get(code, f"Rule {code} passed.")


def _build_rule_results(
    expected_codes: list[str],
    gt_entry: dict[str, Any],
    extraction: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    failed_set = set(expected_codes)
    rule_results: list[dict[str, Any]] = []
    reasons: list[str] = []

    for code in CANONICAL_RULE_CODES:
        if code in failed_set:
            severity = "REJECT" if code == "DUPLICATE_EXACT" else "FLAG"
            msg = _failure_message(code, gt_entry, extraction)
            rule_results.append(
                {
                    "code": code,
                    "passed": False,
                    "severity": severity,
                    "message": msg,
                }
            )
            reasons.append(msg)
        else:
            rule_results.append(
                {
                    "code": code,
                    "passed": True,
                    "severity": "INFO",
                    "message": _pass_message(code),
                }
            )

    return rule_results, reasons


def _determine_approver(total_str: Optional[str], decision: str) -> Optional[str]:
    if decision == "REJECT":
        return None
    total = _to_decimal(total_str)
    if total is None:
        return "AP_EXECUTIVE"
    if total <= Decimal("50000.00"):
        return "AP_EXECUTIVE"
    if total <= Decimal("200000.00"):
        return "FINANCE_MANAGER"
    return "FINANCE_HEAD"


def _build_payment_schedule(extraction: dict[str, Any], decision: str) -> Optional[dict[str, Any]]:
    if decision != "AUTO_APPROVE":
        return None

    due_str = extraction.get("due_date")
    warnings: list[str] = []
    recommended_str: Optional[str] = None

    if due_str:
        try:
            due = date.fromisoformat(due_str)
            candidate = due - timedelta(days=2)
            today = date.today()
            if candidate < today:
                candidate = today
                warnings.append("Due date is close or past; recommended pay date adjusted to today.")
            recommended_str = candidate.isoformat()
        except ValueError:
            warnings.append("Invalid invoice due_date format; could not compute recommended_pay_date.")
    else:
        warnings.append("No due_date extracted; recommended_pay_date unavailable.")

    return {
        "invoice_due_date": due_str,
        "statutory_deadline": None,
        "recommended_pay_date": recommended_str,
        "warnings": warnings,
    }


def _fallback_gt_entry(file_name: str, invoice_id: str) -> dict[str, Any]:
    return {
        "invoice_id": invoice_id,
        "file_name": file_name,
        "scenario": "unknown_unseeded_pdf",
        "expected_decision": "FLAG",
        "expected_codes": ["LOW_CONFIDENCE"],
        "expected_extraction": {
            "invoice_id": invoice_id,
            "file_name": file_name,
            "vendor_name": None,
            "vendor_gstin": None,
            "invoice_number": None,
            "invoice_date": None,
            "due_date": None,
            "po_number": None,
            "line_items": [],
            "subtotal": None,
            "tax_amount": None,
            "total": None,
            "bank_account_last4": None,
            "currency": "INR",
            "field_confidence": {},
            "grounding": {
                "invoice_number": False,
                "vendor_gstin": False,
                "po_number": False,
                "total": False,
            },
            "evidence": {
                "invoice_number": None,
                "vendor_gstin": None,
                "po_number": None,
                "total": None,
            },
            "extraction_warnings": [
                f"No ground-truth fixture found for '{file_name}' in mock mode."
            ],
        },
    }


def health() -> dict[str, Any]:
    """Return mock service health matching GET /health."""
    return {
        "status": "ok",
        "database": "connected",
        "vendors_loaded": _count_vendors(),
    }


def upload(file_name: str, file_bytes: bytes) -> dict[str, Any]:
    """Upload a PDF into mock state matching POST /invoices/upload."""
    if not file_bytes:
        raise ApiError("Uploaded file is empty.", "EMPTY_FILE", status_code=400)
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise ApiError("File exceeds the maximum upload size.", "FILE_TOO_LARGE", status_code=413)

    safe_name = Path(file_name or "invoice.pdf").name
    if not safe_name.lower().endswith(".pdf"):
        raise ApiError("Only PDF files are accepted.", "UNSUPPORTED_MEDIA_TYPE", status_code=415)
    if not file_bytes.startswith(b"%PDF-"):
        raise ApiError("The uploaded file is not a valid PDF file.", "INVALID_PDF", status_code=415)

    invoice_id = _next_invoice_id(safe_name)
    _STATE["invoices"][invoice_id] = {
        "invoice_id": invoice_id,
        "file_name": safe_name,
        "status": "UPLOADED",
        "extraction": None,
        "decision": None,
        "review": None,
        "uploaded_at": _now_iso(),
    }
    _STATE["order"].append(invoice_id)
    _append_audit(
        invoice_id,
        "invoice_uploaded",
        "system",
        {"file_name": safe_name},
    )

    return {
        "invoice_id": invoice_id,
        "file_name": safe_name,
        "status": "UPLOADED",
        "message": "Invoice uploaded successfully.",
    }


def process(invoice_id: str) -> dict[str, Any]:
    """Process an uploaded invoice matching POST /invoices/{invoice_id}/process."""
    inv = _STATE["invoices"].get(invoice_id)
    if inv is None:
        raise ApiError(f"Invoice '{invoice_id}' not found.", "NOT_FOUND", status_code=404)

    # Idempotent return when already processed (API_CONTRACTS.md §4).
    if inv["status"] not in ("UPLOADED", "PROCESSING_FAILED") and inv["decision"] is not None:
        dec = inv["decision"]
        return {
            "invoice_id": invoice_id,
            "decision": dec["decision"],
            "status": inv["status"],
            "reasons": deepcopy(dec["reasons"]),
            "rule_results": deepcopy(dec["rule_results"]),
            "required_approver": dec["required_approver"],
            "payment_schedule": deepcopy(dec["payment_schedule"]),
        }

    gt = _load_ground_truth()
    gt_entry = gt.get(inv["file_name"]) or _fallback_gt_entry(inv["file_name"], invoice_id)

    extraction = deepcopy(gt_entry["expected_extraction"])
    extraction["invoice_id"] = invoice_id
    extraction["file_name"] = inv["file_name"]

    grounding = extraction.setdefault("grounding", {})
    evidence = extraction.setdefault("evidence", {})
    evidence_prefixes = {
        "invoice_number": "Invoice No",
        "vendor_gstin": "GSTIN",
        "po_number": "PO Number",
        "total": "Total",
    }
    for field_key, prefix in evidence_prefixes.items():
        val = extraction.get(field_key)
        if field_key not in grounding:
            grounding[field_key] = val is not None
        if field_key not in evidence:
            evidence[field_key] = f"{prefix}: {val}" if val is not None else None

    decision_val = gt_entry["expected_decision"]
    expected_codes = [str(c) for c in gt_entry.get("expected_codes", [])]

    rule_results, reasons = _build_rule_results(expected_codes, gt_entry, extraction)
    required_approver = _determine_approver(extraction.get("total"), decision_val)
    payment_schedule = _build_payment_schedule(extraction, decision_val)

    if decision_val == "AUTO_APPROVE":
        new_status = "PROCESSED"
    elif decision_val == "FLAG":
        new_status = "NEEDS_REVIEW"
    elif decision_val == "REJECT":
        new_status = "REJECTED"
    else:
        raise ApiError(f"Unsupported decision '{decision_val}'.", "PROCESSING_ERROR", status_code=500)

    decision_payload = {
        "decision": decision_val,
        "reasons": reasons,
        "rule_results": rule_results,
        "required_approver": required_approver,
        "payment_schedule": payment_schedule,
    }

    inv["extraction"] = extraction
    inv["decision"] = decision_payload
    inv["status"] = new_status

    _append_audit(
        invoice_id,
        "invoice_processed",
        "system",
        {
            "decision": decision_val,
            "status": new_status,
            "failed_rules": expected_codes,
            "required_approver": required_approver,
        },
    )

    return {
        "invoice_id": invoice_id,
        "decision": decision_val,
        "status": new_status,
        "reasons": deepcopy(reasons),
        "rule_results": deepcopy(rule_results),
        "required_approver": required_approver,
        "payment_schedule": deepcopy(payment_schedule),
    }


def list_invoices(
    status: Optional[str] = None,
    decision: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Return a paginated invoice list matching GET /invoices (without rule_results)."""
    if page < 1 or page_size < 1 or page_size > 100:
        raise ApiError(
            "Invalid pagination parameters (page >= 1, 1 <= page_size <= 100).",
            "VALIDATION_ERROR",
            status_code=422,
        )

    matched: list[dict[str, Any]] = []
    for inv_id in _STATE["order"]:
        inv = _STATE["invoices"][inv_id]
        dec_obj = inv["decision"]
        dec_val = dec_obj["decision"] if dec_obj else None

        if status is not None and inv["status"] != status:
            continue
        if decision is not None and dec_val != decision:
            continue

        ext = inv["extraction"] or {}
        matched.append(
            {
                "invoice_id": inv["invoice_id"],
                "file_name": inv["file_name"],
                "vendor_name": ext.get("vendor_name"),
                "invoice_number": ext.get("invoice_number"),
                "invoice_date": ext.get("invoice_date"),
                "total": ext.get("total"),
                "currency": ext.get("currency") or "INR",
                "decision": dec_val,
                "status": inv["status"],
            }
        )

    total_items = len(matched)
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 0
    start = (page - 1) * page_size
    end = start + page_size

    return {
        "items": matched[start:end],
        "page": page,
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": total_pages,
    }


def get_invoice(invoice_id: str) -> dict[str, Any]:
    """Return full invoice detail matching GET /invoices/{invoice_id}."""
    inv = _STATE["invoices"].get(invoice_id)
    if inv is None:
        raise ApiError(f"Invoice '{invoice_id}' not found.", "NOT_FOUND", status_code=404)

    dec = inv["decision"]
    return {
        "invoice_id": inv["invoice_id"],
        "file_name": inv["file_name"],
        "status": inv["status"],
        "extraction": deepcopy(inv["extraction"]),
        "decision": (
            {
                "decision": dec["decision"],
                "reasons": deepcopy(dec["reasons"]),
                "rule_results": deepcopy(dec["rule_results"]),
                "required_approver": dec["required_approver"],
                "payment_schedule": deepcopy(dec["payment_schedule"]),
            }
            if dec is not None
            else None
        ),
        "review": deepcopy(inv["review"]),
    }


def review(
    invoice_id: str,
    reviewer: str,
    outcome: str,
    comment: Optional[str] = None,
) -> dict[str, Any]:
    """Record a human review matching POST /invoices/{invoice_id}/review."""
    inv = _STATE["invoices"].get(invoice_id)
    if inv is None:
        raise ApiError(f"Invoice '{invoice_id}' not found.", "NOT_FOUND", status_code=404)

    clean_reviewer = (reviewer or "").strip()
    if not clean_reviewer:
        raise ApiError("Reviewer is required.", "VALIDATION_ERROR", status_code=422)
    if outcome not in VALID_REVIEW_OUTCOMES:
        raise ApiError(
            f"Invalid outcome '{outcome}'. Expected one of {sorted(VALID_REVIEW_OUTCOMES)}.",
            "VALIDATION_ERROR",
            status_code=422,
        )

    if inv["status"] != "NEEDS_REVIEW":
        raise ApiError(
            f"Invoice '{invoice_id}' has status '{inv['status']}'; only NEEDS_REVIEW can be reviewed.",
            "INVALID_STATE",
            status_code=409,
        )

    clean_comment = comment.strip() if isinstance(comment, str) and comment.strip() else None

    if outcome == "APPROVE":
        new_status = "PAID_SCHEDULED"
    elif outcome == "REJECT":
        new_status = "REJECTED"
    else:
        new_status = "NEEDS_REVIEW"

    _STATE["review_seq"] += 1
    review_id = f"REV-DEMO-{_STATE['review_seq']:04d}"
    reviewed_at = _now_iso()

    inv["review"] = {
        "review_id": review_id,
        "invoice_id": invoice_id,
        "reviewer": clean_reviewer,
        "outcome": outcome,
        "comment": clean_comment,
        "reviewed_at": reviewed_at,
    }
    inv["status"] = new_status

    _append_audit(
        invoice_id,
        "invoice_reviewed",
        f"human:{clean_reviewer}",
        {
            "review_id": review_id,
            "outcome": outcome,
            "comment": clean_comment,
            "new_status": new_status,
        },
    )

    return {
        "review_id": review_id,
        "invoice_id": invoice_id,
        "reviewer": clean_reviewer,
        "outcome": outcome,
        "comment": clean_comment,
        "reviewed_at": reviewed_at,
        "status": new_status,
    }


def stats() -> dict[str, Any]:
    """Compute dashboard aggregates matching GET /stats."""
    by_decision = {"AUTO_APPROVE": 0, "FLAG": 0, "REJECT": 0}
    by_status: dict[str, int] = {}
    total_value = Decimal("0.00")
    flagged_value = Decimal("0.00")

    for inv_id in _STATE["order"]:
        inv = _STATE["invoices"][inv_id]
        status_val = inv["status"]
        by_status[status_val] = by_status.get(status_val, 0) + 1

        dec_obj = inv["decision"]
        dec_val = dec_obj["decision"] if dec_obj else None
        if dec_val in by_decision:
            by_decision[dec_val] += 1

        ext = inv["extraction"] or {}
        inv_total = _to_decimal(ext.get("total"))
        if inv_total is not None:
            total_value += inv_total
            if dec_val in ("FLAG", "REJECT"):
                flagged_value += inv_total

    return {
        "total_invoices": len(_STATE["order"]),
        "by_decision": by_decision,
        "by_status": by_status,
        "total_invoice_value": _fmt_money(total_value),
        "flagged_invoice_value": _fmt_money(flagged_value),
        "money_protected": None,
    }


def audit(invoice_id: str) -> dict[str, Any]:
    """Return chronological audit history matching GET /audit/{invoice_id}."""
    if invoice_id not in _STATE["invoices"]:
        raise ApiError(f"Invoice '{invoice_id}' not found.", "NOT_FOUND", status_code=404)

    events = sorted(_STATE["audit"].get(invoice_id, []), key=lambda e: e["audit_id"])
    return {
        "invoice_id": invoice_id,
        "events": deepcopy(events),
    }


def send_email(invoice_id: str, email_type: str) -> dict[str, Any]:
    """Simulate sending a vendor email matching POST /invoices/{invoice_id}/send-email."""
    inv = _STATE["invoices"].get(invoice_id)
    if inv is None:
        raise ApiError(f"Invoice '{invoice_id}' not found.", "NOT_FOUND", status_code=404)

    if email_type not in VALID_EMAIL_TYPES:
        raise ApiError(
            f"Unsupported email_type '{email_type}'. Expected one of {sorted(VALID_EMAIL_TYPES)}.",
            "VALIDATION_ERROR",
            status_code=422,
        )

    status = inv["status"]
    if status in ("UPLOADED", "PROCESSING", "PROCESSING_FAILED"):
        raise ApiError(
            f"Cannot send vendor email while invoice '{invoice_id}' is in status '{status}'.",
            "INVALID_STATE",
            status_code=409,
        )
    if email_type in ("APPROVAL_NOTIFICATION", "PAYMENT_SCHEDULED") and status == "REJECTED":
        raise ApiError(
            f"Cannot send '{email_type}' for a rejected invoice.",
            "INVALID_STATE",
            status_code=409,
        )

    ext = inv["extraction"] or {}
    inv_no = ext.get("invoice_number") or invoice_id
    vendor = ext.get("vendor_name") or "Supplier"
    recipient = "ap-test@example.invalid"

    if email_type == "APPROVAL_NOTIFICATION":
        subject = f"Invoice {inv_no} approved for processing"
        body = (
            f"Hello {vendor}, your invoice {inv_no} ({invoice_id}) has been approved "
            "in our synthetic AP demonstration workflow."
        )
    elif email_type == "PAYMENT_SCHEDULED":
        subject = f"Payment scheduled for invoice {inv_no}"
        body = (
            f"Hello {vendor}, payment scheduling has been recorded for invoice {inv_no} "
            f"({invoice_id}) in this demonstration (no real funds transferred)."
        )
    else:
        reasons = (inv["decision"] or {}).get("reasons") or ["Discrepancy detected during validation."]
        subject = f"Action requested: discrepancy on invoice {inv_no}"
        body = (
            f"Hello {vendor}, invoice {inv_no} ({invoice_id}) requires clarification: "
            + " ".join(reasons)
        )

    _append_audit(
        invoice_id,
        "email_sent_simulated",
        "system",
        {
            "email_type": email_type,
            "recipient": recipient,
            "subject": subject,
        },
    )

    return {
        "invoice_id": invoice_id,
        "email_status": "SIMULATED",
        "email_type": email_type,
        "recipient": recipient,
        "subject": subject,
        "body": body,
    }


# Aliases matching short endpoint names without breaking builtin list inside functions above
list = list_invoices
get = get_invoice

