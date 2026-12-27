# Data Contracts

**Status:** Shared team contract. Changes require coordination with Person A, B, and C as applicable.

This document defines the canonical data exchanged by the synthetic-data generator, extraction service, backend, UI, and tests. Field names and enum values are case-sensitive.

## 1. Global conventions

- JSON property names use `snake_case`.
- Dates use ISO 8601 `YYYY-MM-DD`.
- Timestamps use ISO 8601 with timezone, preferably UTC (`Z`).
- Currency is INR (`INR`) unless explicitly supplied otherwise.
- Monetary values are represented internally with Python `Decimal`, rounded/quantized to two decimal places. JSON monetary values should be decimal strings to avoid binary floating-point ambiguity.
- Missing/unknown values are `null`, not empty strings, zero, or fabricated values.
- Arrays with no elements are `[]`.
- Boolean values are actual JSON booleans.
- IDs are stable strings or integers as specified by the owning table. Do not derive IDs from display names.

## 2. Canonical enums

### Decision

- `AUTO_APPROVE`
- `FLAG`
- `REJECT`

### Invoice processing status

- `UPLOADED`
- `PROCESSING`
- `PROCESSED`
- `NEEDS_REVIEW`
- `REJECTED`
- `PAID_SCHEDULED`
- `PROCESSING_FAILED`

`PAID_SCHEDULED` means a payment has been scheduled, not that money has been transferred. `PROCESSING_FAILED` is a technical processing state, not a financial rejection.

### Rule severity

- `INFO`
- `FLAG`
- `REJECT`

### Review outcome

- `APPROVE`
- `REJECT`
- `REQUEST_CORRECTION`

## 3. Extracted invoice payload

The extraction component returns a structured payload. It reports what the document appears to contain; it does not decide whether the invoice is valid.

```json
{
  "invoice_id": "INV-DEMO-0001",
  "file_name": "invoice_0001.pdf",
  "vendor_name": "Fictional Vendor 01",
  "vendor_gstin": "27ABCDE1234F1Z5",
  "invoice_number": "FV-2026-0001",
  "invoice_date": "2026-11-01",
  "due_date": "2026-12-01",
  "po_number": "PO-2026-0001",
  "line_items": [
    {
      "description": "Fictional component",
      "quantity": "2",
      "unit_price": "1250.00",
      "tax_rate": "18.00",
      "line_total": "2500.00"
    }
  ],
  "subtotal": "2500.00",
  "tax_amount": "450.00",
  "total": "2950.00",
  "bank_account_last4": "1234",
  "currency": "INR",
  "field_confidence": {
    "invoice_number": 0.98,
    "vendor_gstin": 0.91,
    "po_number": 0.99,
    "total": 0.97
  },
  "grounding": {
    "invoice_number": true,
    "vendor_gstin": true,
    "po_number": true,
    "total": true
  },
  "evidence": {
    "invoice_number": "Invoice No: FV-2026-0001",
    "vendor_gstin": "GSTIN: 27ABCDE1234F1Z5",
    "po_number": "PO Ref: PO-2026-0001",
    "total": "Grand Total: INR 2,950.00"
  },
  "extraction_warnings": []
}
```

### Field definitions

| Field | Type | Required | Meaning |
|---|---|---:|---|
| `invoice_id` | string | yes | Stable invoice identifier assigned by the application/generator |
| `file_name` | string | yes | Original display filename; never use as a filesystem path |
| `vendor_name` | string or null | yes | Extracted supplier display name |
| `vendor_gstin` | string or null | yes | Extracted GSTIN text |
| `invoice_number` | string or null | yes | Extracted supplier invoice number |
| `invoice_date` | date string or null | yes | Extracted invoice date |
| `due_date` | date string or null | no | Extracted due date, if present |
| `po_number` | string or null | no | Extracted PO reference |
| `line_items` | array | yes | Extracted invoice lines; `[]` if none were reliably found |
| `subtotal` | decimal string or null | no | Extracted subtotal |
| `tax_amount` | decimal string or null | no | Extracted total tax |
| `total` | decimal string or null | yes | Extracted invoice total |
| `bank_account_last4` | string or null | no | Last four digits only, if present |
| `currency` | string | yes | ISO currency code; defaults to `INR` for this demo only when the document/context establishes INR |
| `field_confidence` | object | yes | Model/extractor confidence from 0.0 to 1.0 for each listed field |
| `grounding` | object | yes | Whether the field is supported by identifiable source evidence |
| `evidence` | object | yes | Short source text/snippet or page reference supporting extracted fields |
| `extraction_warnings` | array of strings | yes | OCR, ambiguity, missing-field, or parsing warnings |

`field_confidence` is a confidence estimate, not proof that the value is correct. `grounding` indicates source support, not semantic correctness. A value can be grounded and still fail a business validation.

For fields not listed in `field_confidence`, confidence is unavailable. Do not silently assign `1.0`. Evidence may be a short text snippet or a page/region reference, depending on the extractor implementation.

The extraction component must not invent a value to satisfy a required schema field. Required-but-unreadable values are represented as `null`, with a warning and a low/absent confidence value as appropriate.

## 4. Synthetic source data

All records must be fictional and generated reproducibly using a fixed seed for the demo.

### Vendors: `data/vendors.csv`

Expected demo population: 10 registered vendors plus 2 unknown vendors used to exercise exception handling. The unknown vendors must not be inserted into the registered-vendor reference table.

| Field | Type | Notes |
|---|---|---|
| `vendor_id` | string | Stable fictional ID |
| `name` | string | Fictional business name |
| `gstin` | string | Synthetic format-valid or deliberately invalid value, clearly marked as test data |
| `is_msme` | boolean | Synthetic flag |
| `payment_terms_days` | integer | Synthetic agreed terms |
| `bank_last4` | string | Four digits only |
| `email` | string | Reserved fictional/test domain |

### Purchase orders: `data/purchase_orders.csv`

Expected: approximately 40 PO headers or line records as defined by the generator. The implementation must choose and document whether each CSV row represents a PO header or a PO line. The recommended relational representation is one PO header with one or more PO lines.

Canonical fields:

- `po_number`
- `vendor_id`
- `description`
- `quantity`
- `unit_price`
- `total_amount`
- `gst_rate`

If using multiple lines per PO, use a stable `po_line_id` and aggregate/compare at line level. Do not assume description alone is a unique key.

### Goods receipts: `data/receipts.csv`

Each row represents a received quantity for a PO line or uniquely identified item:

- `receipt_id`
- `po_number`
- `po_line_id` (required when PO has multiple lines)
- `description`
- `quantity_received`
- `received_date`

When multiple receipts exist for the same PO line, sum accepted `quantity_received` values before comparing with invoiced quantity. The generator must not create received quantity above ordered quantity unless intentionally constructing a labelled test exception.

## 5. Deterministic validation result

Each rule produces a `RuleResult`:

```json
{
  "code": "PRICE_MISMATCH",
  "passed": false,
  "severity": "FLAG",
  "message": "The invoice unit price is outside the permitted PO variance."
}
```

Fields:
- `code`: stable machine-readable rule code.
- `passed`: true when the rule passes.
- `severity`: `INFO`, `FLAG`, or `REJECT`.
- `message`: concise human-readable explanation based on the actual comparison.

Canonical rule codes:

| Rule code | Purpose | Expected severity when triggered |
|---|---|---|
| `LOW_CONFIDENCE` | Required decision-critical field is missing, ungrounded, or below configured confidence threshold | `FLAG` |
| `VENDOR_UNKNOWN` | Extracted vendor cannot be matched to a registered vendor | `FLAG` |
| `GSTIN_FORMAT` | GSTIN fails the configured format check | `FLAG` |
| `DUPLICATE_EXACT` | Same registered vendor and invoice number already exists | `REJECT` |
| `DUPLICATE_POSSIBLE` | Possible duplicate based on configured secondary matching signals | `FLAG` |
| `PO_MISSING` | Referenced PO cannot be found or is not associated with the vendor | `FLAG` |
| `PRICE_MISMATCH` | Invoice unit price exceeds the allowed variance from PO unit price | `FLAG` |
| `QTY_OVER_RECEIVED` | Invoice quantity exceeds accepted received quantity | `FLAG` |
| `MATHS_ERROR` | Invoice line totals/subtotal/tax/total do not reconcile under the documented rounding policy | `FLAG` |
| `BANK_CHANGED` | Invoice bank last-four differs from the registered vendor record | `FLAG` |

### Rule semantics

1. **LOW_CONFIDENCE:** Apply to decision-critical fields needed for a rule, at minimum vendor identity, invoice number, PO number, and total. A missing required value, ungrounded value, or confidence below the configured threshold triggers a flag. Keep the specific field names in the rule message/metadata. The threshold must be one shared configuration value, not independently hardcoded by modules.
2. **VENDOR_UNKNOWN:** Match against the registered vendor master. Do not auto-create a vendor from invoice content.
3. **GSTIN_FORMAT:** Check syntax/format only. This does not verify GST registration or status against a government service.
4. **DUPLICATE_EXACT:** Compare normalized vendor identity plus normalized invoice number against existing invoices. This is a hard rejection in the demo rules.
5. **DUPLICATE_POSSIBLE:** Use documented secondary signals, such as same vendor and same total/date within a configured window. It must not be described as a confirmed duplicate.
6. **PO_MISSING:** A PO that does not exist or belongs to a different vendor is treated as unavailable for matching.
7. **PRICE_MISMATCH:** Calculate percentage variance using `Decimal`. Exactly 2.00% is within tolerance; only a variance greater than 2.00% triggers the rule. Formula: `abs(invoice_unit_price - po_unit_price) / po_unit_price * 100`. Handle zero PO unit price explicitly as invalid reference data rather than dividing by zero.
8. **QTY_OVER_RECEIVED:** Compare invoiced quantity with the sum of accepted receipts for the matched PO line. If multiple invoice/PO lines cannot be mapped unambiguously, flag for review rather than guessing. Also report quantity above ordered quantity if relevant.
9. **MATHS_ERROR:** Recalculate line totals, subtotal, tax, and grand total using `Decimal` and the documented currency rounding method (round each line to two decimal places, then sum rounded lines; tax rounding must be consistent). Compare currency-rounded amounts exactly. Do not use an unexplained ₹1.00 tolerance.
10. **BANK_CHANGED:** Compare only the last four digits available in the invoice with the registered vendor's last four. A mismatch flags for review. Never update the vendor master from the invoice.

## 6. Decision response

```json
{
  "invoice_id": "INV-DEMO-0001",
  "decision": "AUTO_APPROVE",
  "status": "PROCESSED",
  "reasons": [],
  "rule_results": [],
  "required_approver": "AP_EXECUTIVE",
  "payment_schedule": {
    "invoice_due_date": "2026-12-01",
    "statutory_deadline": null,
    "recommended_pay_date": "2026-11-30",
    "warnings": []
  }
}
```

- `decision` is one of the canonical decision values.
- `status` is one of the processing statuses.
- `reasons` is an array of concise explanations.
- `rule_results` is the full ordered array of rule outcomes.
- `required_approver` is a role string or `null`.
- `payment_schedule` may be `null` if insufficient data exists.

Decision precedence:
1. Any triggered `REJECT` severity rule results in `REJECT`.
2. Otherwise, any triggered `FLAG` severity rule results in `FLAG`.
3. Otherwise, result is `AUTO_APPROVE`.

The backend must preserve the automated decision even after a human review. Store the human review as a separate record.
`AUTO_APPROVE` invoices above the AP Executive limit (50,000.00) are set to `NEEDS_REVIEW` until a human approves them; see `API_CONTRACTS.md`.

## 7. Approval routing assumptions

The current demo thresholds are configurable assumptions:

| Invoice total (INR) | Required approver |
|---:|---|
| `<= 50000.00` | `AP_EXECUTIVE` |
| `50000.01` to `200000.00` | `FINANCE_MANAGER` |
| `> 200000.00` | `FINANCE_HEAD` |

These are not verified company policy. Keep thresholds in configuration, not scattered through code.

## 8. Payment schedule

Fields:
- `invoice_due_date`: due date extracted from invoice or derived only under an explicitly documented terms rule.
- `statutory_deadline`: nullable. Populate only when the relevant legal rule, vendor eligibility, start date, and calculation method have been approved by the project supervisor/finance/legal authority.
- `recommended_pay_date`: nullable recommended date, not a completed payment.
- `warnings`: array of caveats or missing inputs.

Do not silently assert an MSME statutory deadline based only on an `is_msme` boolean. The applicable rule and required metadata must be confirmed first.

## 9. Human review record

```json
{
  "review_id": "REV-DEMO-0001",
  "invoice_id": "INV-DEMO-0001",
  "reviewer": "Finance Manager",
  "outcome": "APPROVE",
  "comment": "PO and receipt evidence checked.",
  "reviewed_at": "2026-12-01T10:00:00Z"
}
```

Review is a separate human action. Do not overwrite the automated rule results or original decision. Only invoices in `NEEDS_REVIEW` may be reviewed through the review endpoint, unless a future contract explicitly introduces another workflow.

## 10. Audit event

```json
{
  "audit_id": 1,
  "invoice_id": "INV-DEMO-0001",
  "event_type": "invoice_decision_created",
  "actor": "system",
  "details": {},
  "created_at": "2026-12-01T10:00:00Z"
}
```

Audit records are append-only and returned in chronological order. `details` must not contain secrets, full bank account numbers, or unnecessary sensitive data.
Event types emitted by the backend include: `invoice_uploaded`, `invoice_processing_started`, `extraction_failed`, `processing_failed`, `invoice_decision_created`, `approval_routed`, `payment_scheduled`, `summary_generated`, `review_recorded` and `email_sent_simulated`.

## 11. Ground truth

`data/ground_truth.json` stores the expected extraction/decision facts for synthetic invoices. It is for evaluation and tests, not runtime decision-making.

Each invoice entry should identify:
- Stable `invoice_id` and PDF filename.
- Expected extracted values.
- Expected decision.
- Expected triggered rule codes.
- Optional scenario label explaining the intentionally injected issue.

The 40 expected decisions must total 28 `AUTO_APPROVE`, 11 `FLAG`, and 1 `REJECT`.

## 12. SQLite logical tables

Minimum logical tables:

- `vendors`
- `purchase_orders`
- `purchase_order_lines` (recommended when POs contain multiple lines)
- `receipts`
- `invoices`
- `decisions`
- `reviews`
- `audit_log`

Use primary keys, foreign keys, uniqueness constraints where appropriate, and indexes for common lookup fields. The physical schema is owned by Person C and must preserve the shared field semantics above.

## 13. Resolved implementation decisions (and remaining open items)

- **PO CSV shape (Resolved):** One flattened line-per-row format in `data/purchase_orders.csv` with `po_line_id, po_number, vendor_id, description, quantity, unit_price, total_amount, gst_rate`; `data/receipts.csv` includes `receipt_id, po_number, po_line_id, description, quantity_received, received_date`.
- **`vendors.csv` `is_msme` encoding (Resolved):** Lowercase `true`/`false` booleans in CSV, parsed into Python `bool`.
- **Duplicate-possible signals (Resolved):** Same vendor + same `total` + same `invoice_date` with a different `invoice_number`, referencing an earlier valid invoice.
- **Line-item matching:** Match via `po_number` + `po_line_id` / normalized `description`; flag for review when ambiguous.
- **Remaining open items before B/C integration:**
  - Shared confidence threshold (`LOW_CONFIDENCE`) across `extraction/` and `backend/`.
  - Exact approved legal basis and calculation for any MSME statutory deadline.
  - Exact extraction evidence representation for live OCR/LLM output (snippet, page number, or bounding box).
