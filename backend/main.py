
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field

from backend.rules import find_vendor

import logging
from contextlib import asynccontextmanager

from backend.db import get_db, BASE_DIR, init_db, resolve_storage_path
from backend.load_data import seed_if_empty
from backend.routing import FINANCE_HEAD, FINANCE_MANAGER

import math
from typing import Literal, Optional

from fastapi import Query
from fastapi.exceptions import RequestValidationError

from backend.audit import log_event
from backend.services.processor import process_invoice
from backend.services.extraction_adapter import extract_for_invoice, ExtractionUnavailable


import os
import json
import uuid

from pathlib import Path
from datetime import datetime, timezone

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse

from backend.db import get_db, BASE_DIR
logger = logging.getLogger("ap_backend")


@asynccontextmanager
async def lifespan(app):
    init_db()  # safe to repeat: CREATE TABLE IF NOT EXISTS
    try:
        seed_if_empty()
    except Exception:
        # Keep the API up; /health will show vendors_loaded = 0.
        logger.exception("Reference data seeding failed.")
    yield

app = FastAPI(
    title="Accounts Payable AI Employee",
    description="AI-assisted invoice processing backend",
    version="1.0.0",
    lifespan =lifespan,
)
@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    if isinstance(exc.detail, dict):
        error_body = exc.detail
    else:
        error_body = {
            "detail": str(exc.detail),
            "code": "HTTP_ERROR"
        }

    return JSONResponse(
        status_code=exc.status_code,
        content=error_body
    )

UPLOAD_DIR = resolve_storage_path("UPLOAD_DIR", BASE_DIR / "backend" / "uploads")


MAX_UPLOAD_SIZE = int(
    os.getenv("MAX_UPLOAD_SIZE", 10 * 1024 * 1024)
)


def current_timestamp():
    return datetime.now(timezone.utc).isoformat()


@app.get("/health")
def health_check():

    try:
        with get_db() as conn:
            vendor_count = conn.execute(
                "SELECT COUNT(*) FROM vendors"
            ).fetchone()[0]

        return {
            "status": "ok",
            "database": "connected",
            "vendors_loaded": vendor_count
        }

    except Exception:
        raise HTTPException(
            status_code=503,
            detail={
                "detail": "Database is unavailable.",
                "code": "DATABASE_UNAVAILABLE"
            }
        )


@app.post("/invoices/upload", status_code=201)
async def upload_invoice(file: UploadFile = File(...)):

    if file.content_type != "application/pdf":
        raise HTTPException(
            status_code=415,
            detail={
                "detail": "Only PDF files are accepted.",
                "code": "UNSUPPORTED_MEDIA_TYPE"
            }
        )

    content = await file.read(MAX_UPLOAD_SIZE + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail={
                "detail": "Uploaded file is empty.",
                "code": "EMPTY_FILE"
            }
        )

    if len(content) > MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=413,
            detail={
                "detail": "File exceeds the maximum upload size.",
                "code": "FILE_TOO_LARGE"
            }
        )

    if not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=415,
            detail={
                "detail": "The uploaded file is not a valid PDF file.",
                "code": "INVALID_PDF"
            }
        )

    # Never use the original filename as a storage path.
    invoice_id = "INV-" + uuid.uuid4().hex[:12].upper()

    safe_file_name = Path(
        file.filename or "invoice.pdf"
    ).name

    server_file_name = invoice_id + ".pdf"

    UPLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    stored_path = UPLOAD_DIR / server_file_name

    try:
        stored_path.write_bytes(content)

        with get_db() as conn:

            conn.execute("""
                INSERT INTO invoices (
                    invoice_id,
                    file_name,
                    stored_path,
                    uploaded_at,
                    status
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                invoice_id,
                safe_file_name,
                str(stored_path),
                current_timestamp(),
                "UPLOADED"
            ))

            conn.execute("""
                INSERT INTO audit_log (
                    invoice_id,
                    event_type,
                    actor,
                    details_json,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                invoice_id,
                "invoice_uploaded",
                "system",
                json.dumps({
                    "file_name": safe_file_name
                }),
                current_timestamp()
            ))

    except Exception:
        if stored_path.exists():
            stored_path.unlink()

        raise HTTPException(
            status_code=500,
            detail={
                "detail": "Unable to save the invoice.",
                "code": "UPLOAD_FAILED"
            }
        )

    return {
        "invoice_id": invoice_id,
        "file_name": safe_file_name,
        "status": "UPLOADED",
        "message": "Invoice uploaded successfully."
    }
InvoiceStatus = Literal[
    "UPLOADED", "PROCESSING", "PROCESSED", "NEEDS_REVIEW",
    "REJECTED", "PAID_SCHEDULED", "PROCESSING_FAILED",
]
DecisionValue = Literal["AUTO_APPROVE", "FLAG", "REJECT"]


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    problems = "; ".join(
        f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
    )
    return JSONResponse(
        status_code=422,
        content={"detail": f"Invalid request: {problems}", "code": "VALIDATION_ERROR"},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request, exc):
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred.", "code": "INTERNAL_ERROR"},
    )


def _api_error(status: int, detail: str, code: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"detail": detail, "code": code})


def _get_invoice_or_404(conn, invoice_id: str):
    row = conn.execute(
        "SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)
    ).fetchone()
    if not row:
        raise _api_error(404, "Invoice not found.", "INVOICE_NOT_FOUND")
    return row


def _latest_decision(conn, invoice_id: str):
    d = conn.execute(
        "SELECT * FROM decisions WHERE invoice_id = ? ORDER BY decision_id DESC LIMIT 1",
        (invoice_id,),
    ).fetchone()
    if not d:
        return None
    return {
        "decision": d["decision"],
        "reasons": json.loads(d["reasons_json"]),
        "rule_results": json.loads(d["rule_results_json"]),
        "required_approver": d["required_approver"],
        "payment_schedule": (
            json.loads(d["payment_schedule_json"]) if d["payment_schedule_json"] else None
        ),
    }


@app.post("/invoices/{invoice_id}/process")
def process_invoice_endpoint(invoice_id: str):
    with get_db() as conn:
        row = _get_invoice_or_404(conn, invoice_id)

        if row["status"] in ("UPLOADED", "PROCESSING_FAILED"):
            try:
                payload = extract_for_invoice(row)
            except ExtractionUnavailable as exc:
                with conn:
                    conn.execute(
                        "UPDATE invoices SET status = 'PROCESSING_FAILED' WHERE invoice_id = ?",
                        (invoice_id,),
                    )
                    log_event(conn, invoice_id, "extraction_failed", "system", {"reason": str(exc)})
                raise _api_error(503, "Invoice extraction is unavailable.", "EXTRACTION_FAILED")

            try:
                return process_invoice(conn, payload)
            except ValueError:
                raise _api_error(409, "Invoice cannot be processed in its current state.", "INVALID_STATE")
            except Exception:
                raise _api_error(500, "Invoice processing failed.", "PROCESSING_FAILED")

        if row["status"] == "PROCESSING":
            raise _api_error(409, "Invoice is currently being processed.", "ALREADY_PROCESSING")

        # Already processed: return the existing result, create nothing new.
        existing = _latest_decision(conn, invoice_id)
        if not existing:
            raise _api_error(409, "Invoice has no decision to return.", "INVALID_STATE")
        return {
            "invoice_id": invoice_id,
            "status": row["status"],
            "summary_text": row["summary_text"],
            "email_draft": row["email_draft"],
            **existing,
        }

@app.get("/invoices")
def list_invoices(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[InvoiceStatus] = None,
    decision: Optional[DecisionValue] = None,
):
    where, params = [], []
    if status:
        where.append("i.status = ?")
        params.append(status)
    if decision:
        where.append("d.decision = ?")
        params.append(decision)
    clause = ("WHERE " + " AND ".join(where)) if where else ""

    base = (
        "FROM invoices i LEFT JOIN decisions d ON d.decision_id = "
        "(SELECT MAX(decision_id) FROM decisions WHERE invoice_id = i.invoice_id)"
    )

    with get_db() as conn:
        total_items = conn.execute(f"SELECT COUNT(*) {base} {clause}", params).fetchone()[0]
        rows = conn.execute(
            f"""SELECT i.invoice_id, i.file_name, i.vendor_name, i.invoice_number,
                       i.invoice_date, i.total, i.currency, i.status, d.decision
                {base} {clause}
                ORDER BY i.uploaded_at DESC, i.invoice_id
                LIMIT ? OFFSET ?""",
            params + [page_size, (page - 1) * page_size],
        ).fetchall()

    return {
        "items": [dict(r) for r in rows],
        "page": page,
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": math.ceil(total_items / page_size) if total_items else 0,
    }


@app.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: str):
    with get_db() as conn:
        row = _get_invoice_or_404(conn, invoice_id)

        extraction_ran = (
            any(row[c] is not None for c in ("vendor_name", "invoice_number", "total"))
            or row["line_items_json"] != "[]"
        )
        extraction = None
        if extraction_ran:
            extraction = {
                "invoice_id": row["invoice_id"],
                "file_name": row["file_name"],
                "vendor_name": row["vendor_name"],
                "vendor_gstin": row["vendor_gstin"],
                "invoice_number": row["invoice_number"],
                "invoice_date": row["invoice_date"],
                "due_date": row["due_date"],
                "po_number": row["po_number"],
                "line_items": json.loads(row["line_items_json"]),
                "subtotal": row["subtotal"],
                "tax_amount": row["tax_amount"],
                "total": row["total"],
                "bank_account_last4": row["bank_account_last4"],
                "currency": row["currency"],
                "field_confidence": json.loads(row["field_confidence_json"]),
                "grounding": json.loads(row["grounding_json"]),
                "evidence": json.loads(row["evidence_json"]),
                "extraction_warnings": json.loads(row["extraction_warnings_json"]),
            }

        review = None
        r = conn.execute(
    "SELECT * FROM reviews WHERE invoice_id = ? ORDER BY review_id DESC LIMIT 1",
    (invoice_id,),
).fetchone()
        if r:
            review = {
                "review_id": f"REV-{r['review_id']:06d}",
                "reviewer": r["reviewer"],
                "outcome": r["outcome"],
                "comment": r["comment"],
                "reviewed_at": r["reviewed_at"],
            }

        return {
            "invoice_id": row["invoice_id"],
            "file_name": row["file_name"],
            "status": row["status"],
            "extraction": extraction,
            "decision": _latest_decision(conn, invoice_id),
            "review": review,
            "summary_text": row["summary_text"],
            "email_draft": row["email_draft"],
        }  


@app.get("/audit/{invoice_id}")
def get_audit(invoice_id: str):
    with get_db() as conn:
        _get_invoice_or_404(conn, invoice_id)
        rows = conn.execute(
            "SELECT * FROM audit_log WHERE invoice_id = ? ORDER BY created_at, audit_id",
            (invoice_id,),
        ).fetchall()

    return {
        "invoice_id": invoice_id,
        "events": [
            {
                "audit_id": r["audit_id"],
                "event_type": r["event_type"],
                "actor": r["actor"],
                "details": json.loads(r["details_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ],
    }

class ReviewBody(BaseModel):
    reviewer: str = Field(..., min_length=1, max_length=100)
    outcome: Literal["APPROVE", "REJECT", "REQUEST_CORRECTION"]
    comment: Optional[str] = Field(None, max_length=1000)


# Review outcome -> resulting status. REQUEST_CORRECTION keeps the invoice in NEEDS_REVIEW.
REVIEW_STATUS = {
    "APPROVE": "PAID_SCHEDULED",
    "REJECT": "REJECTED",
    "REQUEST_CORRECTION": "NEEDS_REVIEW",
}


@app.post("/invoices/{invoice_id}/review", status_code=201)
def review_invoice(invoice_id: str, body: ReviewBody):
    reviewer = body.reviewer.strip()
    if not reviewer:
        raise _api_error(422, "Reviewer must not be blank.", "VALIDATION_ERROR")

    new_status = REVIEW_STATUS[body.outcome]
    reviewed_at = current_timestamp()

    with get_db() as conn:
        row = _get_invoice_or_404(conn, invoice_id)
        if row["status"] != "NEEDS_REVIEW":
            raise _api_error(
                409, "Only invoices in NEEDS_REVIEW can be reviewed.", "INVALID_STATE"
            )

        decision = _latest_decision(conn, invoice_id)
        required_approver = decision["required_approver"] if decision else None
        schedule = decision["payment_schedule"] if decision else None

        # The WHERE guard makes concurrent reviews safe: only one can win.
        updated = conn.execute(
            "UPDATE invoices SET status = ? WHERE invoice_id = ? AND status = 'NEEDS_REVIEW'",
            (new_status, invoice_id),
        )
        if updated.rowcount == 0:
            raise _api_error(409, "Invoice was already reviewed.", "INVALID_STATE")

        cur = conn.execute(
            """INSERT INTO reviews (invoice_id, reviewer, outcome, comment, reviewed_at)
               VALUES (?, ?, ?, ?, ?)""",
            (invoice_id, reviewer, body.outcome, body.comment, reviewed_at),
        )
        review_id = cur.lastrowid

        log_event(
            conn,
            invoice_id,
            "review_recorded",
            f"human:{reviewer}",
            {
                "outcome": body.outcome,
                "comment": body.comment,
                "previous_status": "NEEDS_REVIEW",
                "new_status": new_status,
                "required_approver": required_approver,
            },
        )

        # Schedule payment only after required human approval is recorded.
        if body.outcome == "APPROVE" and schedule is not None:
            log_event(
                conn,
                invoice_id,
                "payment_scheduled",
                "system",
                {
                    **schedule,
                    "approved_by": reviewer,
                    "required_approver": required_approver,
                },
            )

    # The original automated decision in `decisions` is never modified.
    return {
        "review_id": f"REV-{review_id:06d}",
        "invoice_id": invoice_id,
        "reviewer": reviewer,
        "outcome": body.outcome,
        "comment": body.comment,
        "reviewed_at": reviewed_at,
        "status": new_status,
    }


def _to_decimal(value) -> Optional[Decimal]:
    try:
        return Decimal(str(value)) if value is not None else None
    except InvalidOperation:
        return None


@app.get("/stats")
def get_stats():
    with get_db() as conn:
        rows = conn.execute(
            """SELECT i.status, i.total, d.decision
               FROM invoices i
               LEFT JOIN decisions d ON d.decision_id =
                   (SELECT MAX(decision_id) FROM decisions WHERE invoice_id = i.invoice_id)"""
        ).fetchall()

    by_decision = {"AUTO_APPROVE": 0, "FLAG": 0, "REJECT": 0}
    by_status: dict = {}
    total_value = Decimal("0.00")
    flagged_value = Decimal("0.00")
    money_protected = Decimal("0.00")

    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        if r["decision"] in by_decision:
            by_decision[r["decision"]] += 1

        amount = _to_decimal(r["total"])
        if amount is not None:
            total_value += amount
            if r["decision"] in ("FLAG", "REJECT"):
                flagged_value += amount
            if r["decision"] == "REJECT" or (
                r["decision"] == "FLAG" and r["status"] in ("NEEDS_REVIEW", "REJECTED")
            ):
                money_protected += amount

    cents = Decimal("0.01")
    return {
        "total_invoices": len(rows),
        "by_decision": by_decision,
        "by_status": by_status,
        "total_invoice_value": str(total_value.quantize(cents)),
        "flagged_invoice_value": str(flagged_value.quantize(cents)),
        "money_protected": str(money_protected.quantize(cents)),
    }


EmailType = Literal["APPROVAL_NOTIFICATION", "CORRECTION_REQUEST", "PAYMENT_SCHEDULED"]
FALLBACK_RECIPIENT = "ap-test@example.invalid"
SIMULATION_NOTE = "This is a simulated message for the project demonstration."


class EmailBody(BaseModel):
    email_type: EmailType


@app.post("/invoices/{invoice_id}/send-email")
def send_email(invoice_id: str, body: EmailBody):
    with get_db() as conn:
        row = _get_invoice_or_404(conn, invoice_id)
        status = row["status"]
        decision = _latest_decision(conn, invoice_id)
        schedule = decision["payment_schedule"] if decision else None
        required_approver = decision["required_approver"] if decision else None
        elevated_required = required_approver in (FINANCE_MANAGER, FINANCE_HEAD)
        approved_for_payment = (
            status == "PAID_SCHEDULED"
            or (status == "PROCESSED" and not elevated_required)
        )
        ref = row["invoice_number"] or invoice_id

        if body.email_type == "APPROVAL_NOTIFICATION":
            valid = approved_for_payment or status == "NEEDS_REVIEW"
            if status == "NEEDS_REVIEW":
                approver_label = required_approver or "human reviewer"
                subject = f"Approval required for invoice {ref}"
                text = f"Invoice {ref} requires approval from {approver_label}."
            else:
                subject = f"Invoice {ref} approved"
                text = f"Invoice {ref} has been approved for payment processing."
        elif body.email_type == "CORRECTION_REQUEST":
            valid = status == "NEEDS_REVIEW"
            subject = f"Correction needed for invoice {ref}"
            text = f"Invoice {ref} needs correction or clarification before it can be approved."
        else:  # PAYMENT_SCHEDULED
            pay_date = schedule.get("recommended_pay_date") if schedule else None
            valid = approved_for_payment and bool(pay_date)
            subject = f"Payment scheduled for invoice {ref}"
            text = f"Payment for invoice {ref} is planned for {pay_date}."

        if not valid:
            raise _api_error(
                409,
                "This email type is not valid for the invoice's current state.",
                "INVALID_STATE",
            )

        vendor = find_vendor(conn, dict(row))
        recipient = vendor["email"] if vendor else FALLBACK_RECIPIENT

        # Simulation only: no SMTP, nothing is sent.
        log_event(
            conn,
            invoice_id,
            "email_sent_simulated",
            "system",
            {"email_type": body.email_type, "recipient": recipient},
        )

    return {
        "invoice_id": invoice_id,
        "email_status": "SIMULATED",
        "email_type": body.email_type,
        "recipient": recipient,
        "subject": subject,
        "body": f"{text}\n\n{SIMULATION_NOTE}",
    }