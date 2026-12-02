
import json
from datetime import datetime, timezone

from backend.rules import run_rules
from backend.decision import decide
from backend.audit import log_event


def current_timestamp():
    return datetime.now(timezone.utc).isoformat()


def process_invoice(conn, payload):
    """
    payload can be an ExtractionPayload Pydantic model
    or a dictionary containing extracted invoice fields.
    """

    if hasattr(payload, "model_dump"):
        invoice = payload.model_dump()
    else:
        invoice = dict(payload)

    invoice_id = invoice["invoice_id"]

    existing = conn.execute(
        "SELECT * FROM invoices WHERE invoice_id = ?",
        (invoice_id,)
    ).fetchone()

    if not existing:
        raise ValueError("Invoice does not exist. Upload it first.")

    if existing["status"] not in ("UPLOADED", "PROCESSING_FAILED"):
        raise ValueError(
            f"Invoice cannot be processed from status {existing['status']}."
        )

    # Persist extraction output before running validation.
    line_items = invoice.get("line_items", [])
    confidence = invoice.get("field_confidence", {})
    grounding = invoice.get("grounding", {})
    evidence = invoice.get("evidence", {})
    warnings = invoice.get("extraction_warnings", [])

    with conn:
        conn.execute(
            """
            UPDATE invoices
            SET
                vendor_name = ?,
                vendor_gstin = ?,
                invoice_number = ?,
                invoice_date = ?,
                due_date = ?,
                po_number = ?,
                line_items_json = ?,
                subtotal = ?,
                tax_amount = ?,
                total = ?,
                bank_account_last4 = ?,
                currency = ?,
                field_confidence_json = ?,
                grounding_json = ?,
                evidence_json = ?,
                extraction_warnings_json = ?,
                status = 'PROCESSING'
            WHERE invoice_id = ?
            """,
            (
                invoice.get("vendor_name"),
                invoice.get("vendor_gstin"),
                invoice.get("invoice_number"),
                invoice.get("invoice_date"),
                invoice.get("due_date"),
                invoice.get("po_number"),
                json.dumps(line_items),
                invoice.get("subtotal"),
                invoice.get("tax_amount"),
                invoice.get("total"),
                invoice.get("bank_account_last4"),
                invoice.get("currency", "INR"),
                json.dumps(confidence),
                json.dumps(grounding),
                json.dumps(evidence),
                json.dumps(warnings),
                invoice_id
            )
        )

        log_event(
            conn,
            invoice_id,
            "invoice_processing_started",
            "system",
            {"invoice_id": invoice_id}
        )

    # Use the persisted invoice fields as the basis for validation.
    results = run_rules(conn, invoice)
    outcome = decide(results)

    decision = outcome["decision"]

    if decision == "AUTO_APPROVE":
        status = "PROCESSED"
    elif decision == "FLAG":
        status = "NEEDS_REVIEW"
    else:
        status = "REJECTED"

    timestamp = current_timestamp()

    with conn:
        conn.execute(
            """
            INSERT INTO decisions (
                invoice_id,
                decision,
                reasons_json,
                rule_results_json,
                required_approver,
                payment_schedule_json,
                decided_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                invoice_id,
                decision,
                json.dumps(outcome["reasons"]),
                json.dumps(outcome["rule_results"]),
                None,
                None,
                timestamp
            )
        )

        conn.execute(
            """
            UPDATE invoices
            SET status = ?, summary_text = ?
            WHERE invoice_id = ?
            """,
            (
                status,
                "; ".join(outcome["reasons"])
                if outcome["reasons"]
                else "All validation rules passed.",
                invoice_id
            )
        )

        log_event(
            conn,
            invoice_id,
            "invoice_decision_created",
            "system",
            {
                "decision": decision,
                "status": status,
                "reasons": outcome["reasons"],
                "rule_results": outcome["rule_results"]
            }
        )

    return {
        "invoice_id": invoice_id,
        "decision": decision,
        "status": status,
        "reasons": outcome["reasons"],
        "rule_results": outcome["rule_results"]
    }
