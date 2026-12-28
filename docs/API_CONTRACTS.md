# API Contracts

**Status:** Shared team contract. Person C owns the backend implementation and maintains this document with team agreement.

Base URL for local development: `http://127.0.0.1:8000`

All request and response bodies use JSON unless the endpoint explicitly accepts a file upload.

## 1. General conventions

- JSON keys use `snake_case`.
- Dates use `YYYY-MM-DD`; timestamps use ISO 8601 with timezone.
- Money values are decimal strings with two fractional digits.
- Missing optional values are `null`; empty collections are `[]`.
- The UI communicates with the backend only through these APIs. It must not access SQLite directly.
- API errors use the common error envelope below.
- Do not expose local filesystem paths, secrets, full bank account numbers, or raw stack traces.

### Error envelope

```json
{
  "detail": "A concise explanation of the problem.",
  "code": "VALIDATION_ERROR"
}
```

`code` is a stable machine-readable code. `detail` is safe for display/logging. Internal exception details belong in server logs after sensitive values are removed.

Common HTTP statuses:
- `400 Bad Request`: malformed or logically invalid request.
- `404 Not Found`: invoice/resource does not exist.
- `409 Conflict`: resource exists but its current state does not allow the action, or duplicate conflict.
- `413 Payload Too Large`: upload exceeds configured size limit.
- `415 Unsupported Media Type`: upload is not an accepted PDF media type.
- `422 Unprocessable Entity`: request fields fail schema validation.
- `500 Internal Server Error`: unexpected server-side failure; return a generic safe message.

## 2. `GET /health`

Returns service health and basic runtime counts.

**Success: `200 OK`**

```json
{
  "status": "ok",
  "database": "connected",
  "vendors_loaded": 10
}
```

`vendors_loaded` must be calculated from the database at request time. Do not hardcode `10`. If the database is unavailable, return a non-success status and a safe error response.

## 3. `POST /invoices/upload`

Uploads a PDF and creates an invoice record in `UPLOADED` state.

**Request:** `multipart/form-data`
- `file`: required PDF file.

**Success: `201 Created`**

```json
{
  "invoice_id": "INV-DEMO-0001",
  "file_name": "invoice_0001.pdf",
  "status": "UPLOADED",
  "message": "Invoice uploaded successfully."
}
```

Validation:
- Reject an empty file with `400`.
- Accept only PDF files. Check both declared media type and file signature/content; do not trust the filename alone.
- Return `415` for unsupported file type.
- Enforce a configurable maximum upload size; return `413` when exceeded.
- Reject malformed/unreadable PDFs with a safe validation error or allow them into a clearly marked extraction-failure path, but choose one behavior and test it consistently.
- Generate the server-side storage filename. Never use the user-supplied filename as a path.
- Duplicate-upload behavior: uploading the same file again creates a new upload record unless a future idempotency contract is agreed. Do not silently overwrite the prior file.
- Store the original filename only as display metadata after sanitization.

## 4. `POST /invoices/{invoice_id}/process`

Runs extraction and deterministic validation for an uploaded invoice.

**Request:** no body required.

**Success: `200 OK`**

```json
{
  "invoice_id": "INV-DEMO-0001",
  "decision": "FLAG",
  "status": "NEEDS_REVIEW",
  "reasons": [
    "The extracted total has low confidence."
  ],
  "rule_results": [],
  "required_approver": "AP_EXECUTIVE",
  "payment_schedule": null
}
```

Behavior:
- Process only an invoice in `UPLOADED` or `PROCESSING_FAILED` state.
- **Approval-tier gating:** `AUTO_APPROVE` invoices within AP Executive authority (`<= 50,000.00`) transition to `PROCESSED` and log `payment_scheduled`. `AUTO_APPROVE` invoices requiring `FINANCE_MANAGER` (`50,000.01`–`200,000.00`) or `FINANCE_HEAD` (`> 200,000.00`) authorization—as well as all `FLAG` invoices—route to `NEEDS_REVIEW` and log `payment_schedule_recommended` (recommended date only) until human approval via `POST /invoices/{invoice_id}/review` (`APPROVE` -> `PAID_SCHEDULED`). `REJECT` invoices move to `REJECTED` with `payment_schedule: null` and never enter payment scheduling.
- A repeated request for an already processed invoice must not silently create duplicate decisions or duplicate audit events. Return the existing result or `409`, and use one consistent documented behavior. Recommended: return the existing result with `200` when no explicit reprocess option is supplied.
- Explicit reprocessing, if later required, must be a separate documented operation and must preserve prior decisions/audit history.
- On extraction/provider/schema failure, do not fabricate fields. Persist an explicit failure/low-confidence result and route the invoice to `NEEDS_REVIEW` or `PROCESSING_FAILED` according to the agreed implementation. Do not mark it `AUTO_APPROVE`.
- Deterministic validation and decisioning are performed by Python backend rules, not by the LLM.
- Persist extraction result, rule results, decision, status, and audit event atomically where practical.

## 5. `GET /invoices`

Returns a paginated list of invoices.

**Query parameters:**
- `page`: integer, default `1`, minimum `1`.
- `page_size`: integer, default `20`, range `1` to `100`.
- `status`: optional exact processing status.
- `decision`: optional exact decision.

**Success: `200 OK`**

```json
{
  "items": [
    {
      "invoice_id": "INV-DEMO-0001",
      "file_name": "invoice_0001.pdf",
      "vendor_name": "Fictional Vendor 01",
      "invoice_number": "FV-2026-0001",
      "invoice_date": "2026-11-01",
      "total": "2950.00",
      "currency": "INR",
      "decision": "AUTO_APPROVE",
      "status": "PROCESSED"
    }
  ],
  "page": 1,
  "page_size": 20,
  "total_items": 40,
  "total_pages": 2
}
```

Return `items: []` when no records match. Optional extracted fields may be `null`. The list endpoint should not return full evidence or audit history.

## 6. `GET /invoices/{invoice_id}`

Returns the invoice detail, extraction result, decision, and review summary.

**Success: `200 OK`**

```json
{
  "invoice_id": "INV-DEMO-0001",
  "file_name": "invoice_0001.pdf",
  "status": "PROCESSED",
  "extraction": {},
  "decision": {
    "decision": "AUTO_APPROVE",
    "reasons": [],
    "rule_results": [],
    "required_approver": "AP_EXECUTIVE",
    "payment_schedule": null
  },
  "review": null
}
```

- Return `404` when the ID does not exist.
- `extraction` is `null` if extraction has not run.
- `decision` is `null` if no decision exists.
- `review` is `null` if no human review exists.
- Arrays inside a present object are `[]` when empty.

## 7. `POST /invoices/{invoice_id}/review`

Records a human review for an invoice requiring review.

**Request:**

```json
{
  "reviewer": "Finance Manager",
  "outcome": "APPROVE",
  "comment": "PO and receipt evidence checked."
}
```

`reviewer` and `outcome` are required. `comment` is optional and may be `null`.

**Success: `201 Created`**

```json
{
  "review_id": "REV-DEMO-0001",
  "invoice_id": "INV-DEMO-0001",
  "reviewer": "Finance Manager",
  "outcome": "APPROVE",
  "comment": "PO and receipt evidence checked.",
  "reviewed_at": "2026-12-01T10:00:00Z",
  "status": "PAID_SCHEDULED"
}
```

Rules:
- Only invoices in `NEEDS_REVIEW` may be reviewed.
- Return `409` if the invoice is in another state or already has a final review.
- Do not overwrite the original automated decision or rule results.
- Store the review as a separate record and append an audit event.
- Map the review outcome to the resulting workflow status consistently. `APPROVE` moves to `PAID_SCHEDULED`; `REJECT` to `REJECTED`; `REQUEST_CORRECTION` remains `NEEDS_REVIEW` or moves to a separately agreed correction state. Document the selected behavior in implementation.

## 8. `GET /stats`

Returns dashboard aggregates calculated from persisted records.

**Success: `200 OK`**

```json
{
  "total_invoices": 40,
  "by_decision": {
    "AUTO_APPROVE": 28,
    "FLAG": 11,
    "REJECT": 1
  },
  "by_status": {},
  "total_invoice_value": "0.00",
  "flagged_invoice_value": "0.00",
  "money_protected": "0.00"
}
```

Definitions:
- `total_invoices`: count of invoice records in the selected demo dataset.
- `by_decision`: count of invoices by their latest automated decision. Human review must not rewrite this distribution.
- `by_status`: count of invoices by current workflow status.
- `total_invoice_value`: sum of available extracted invoice totals, counted once per invoice.
- `flagged_invoice_value`: sum of invoice totals whose latest automated decision is `FLAG` or `REJECT`, counted once per invoice.
- `money_protected`: decimal string. Sum of invoice totals where the latest automated decision is `REJECT` (exact duplicates), or the decision is `FLAG` and a human then rejected the invoice (`status = REJECTED`). Flagged invoices still in `NEEDS_REVIEW` are not counted. This is the full invoice value that was blocked from payment, not a savings estimate (an overbilled invoice would save only the overbilled part), so the UI should label it "Value of rejected invoices".

The response must reflect actual database contents. The example counts are the expected demo distribution, not hardcoded response values.

## 9. `GET /audit/{invoice_id}`

Returns the append-only audit history for one invoice.

**Success: `200 OK`**

```json
{
  "invoice_id": "INV-DEMO-0001",
  "events": [
    {
      "audit_id": 1,
      "event_type": "invoice_uploaded",
      "actor": "system",
      "details": {},
      "created_at": "2026-12-01T09:00:00Z"
    }
  ]
}
```

- Return `404` if the invoice does not exist.
- Return `events: []` if it has no audit events.
- Events must be ordered chronologically, with a stable tie-breaker such as `audit_id`.
- Audit records are append-only. Do not update or delete prior events through normal application endpoints.

## 10. `POST /invoices/{invoice_id}/send-email`

Simulates sending a vendor email. This is a demo action only; it must not send a real email.

**Request:**

```json
{
  "email_type": "APPROVAL_NOTIFICATION"
}
```

Allowed `email_type` values should be defined in code and documented. Initial supported values:
- `APPROVAL_NOTIFICATION`
- `CORRECTION_REQUEST`
- `PAYMENT_SCHEDULED`

**Success: `200 OK`**

```json
{
  "invoice_id": "INV-DEMO-0001",
  "email_status": "SIMULATED",
  "email_type": "APPROVAL_NOTIFICATION",
  "recipient": "ap-test@example.invalid",
  "subject": "Invoice update",
  "body": "This is a simulated message for the project demonstration."
}
```

Behavior:
- Use only synthetic/test recipient addresses.
- Do not connect to SMTP or a real email provider.
- Append an `email_sent_simulated` audit event.
- Do not claim that a real email was sent.
- Return `404` for an unknown invoice and `409` when the requested email action is invalid for the invoice's state.
- `APPROVAL_NOTIFICATION` is allowed when an invoice is in `NEEDS_REVIEW` (awaiting human approval) or already approved (`PAID_SCHEDULED`, or `PROCESSED` within `AP_EXECUTIVE` limits), and blocked (`409`) on `REJECTED` or incomplete states.
- `PAYMENT_SCHEDULED` is blocked (`409`) while an invoice is in `NEEDS_REVIEW` (including `AUTO_APPROVE` invoices requiring `FINANCE_MANAGER` or `FINANCE_HEAD` sign-off) or `REJECTED`, and allowed only once approved (`PAID_SCHEDULED`, or `PROCESSED` within `AP_EXECUTIVE` limits).

## 11. Demo reset

Do not expose a public reset endpoint in the demo API. Prefer a local developer command such as `python generator/reset_demo.py` or a documented backend CLI command.

The reset operation must:
- Be explicitly local/demo-only.
- Restore the canonical synthetic dataset.
- Preserve no real data because real data is prohibited.
- Require an explicit operator action.
- Never be exposed unauthenticated on a public deployment.

## 12. Implementation checklist

Before calling the API complete, test:
- All success responses against these shapes.
- Missing/invalid IDs and invalid enum values.
- Empty, oversized, non-PDF, and malformed uploads.
- Duplicate upload behavior.
- Repeated processing behavior.
- Extraction/LLM unavailable and invalid-model-output paths.
- Review state conflicts and duplicate reviews.
- Empty list/stats/audit results.
- Chronological audit ordering.
- Simulated email behavior and audit event.
- No secrets, raw stack traces, full bank details, or local paths in responses.
