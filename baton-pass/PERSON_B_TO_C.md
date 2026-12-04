# Handoff: Person B → Person C (Backend & Rules)

- **Sending Role:** Person B (AI & Reading — `extraction/`)
- **Receiving Role:** Person C (Rules & Backend — `backend/`)
- **Last Updated:** 2026-12-04
- **Commit:** `eae10ee`
- **Branch:** `b-extraction`
- **Status:** Extraction core (`reader.py`, `llm.py`, `prompts.py`, `schema.py`, `grounding.py`, `evaluate.py`) implemented and tested; `summaries.py` **NOT YET IMPLEMENTED**.

---

## 1. Read First

1. [AGENTS.md](../AGENTS.md)
2. [docs/DATA_CONTRACTS.md](../docs/DATA_CONTRACTS.md) (§3 Extraction Payload, §5 Validation Rules)
3. [docs/API_CONTRACTS.md](../docs/API_CONTRACTS.md) (§4 `POST /invoices/{invoice_id}/process`)
4. [baton-pass/SHARED_HANDOFF.md](SHARED_HANDOFF.md)

---

## 2. How to Call `extract_invoice`

```python
from extraction.reader import extract_invoice

payload: dict = extract_invoice(path, invoice_id=None, file_name=None)
```

- `file_name` is always reduced to a base filename (`Path(...).name`), never a directory path.
- `invoice_id` defaults to `INV-DEMO-<digits>` derived from the last digit group in the filename stem (e.g., `invoice_0001.pdf` → `INV-DEMO-0001`), or `INV-DEMO-<8 hex chars of file SHA-256>` if no digits are present.
- **Important for C:** `POST /invoices/upload` saves uploaded files as `data/uploads/<invoice_id>.pdf`. From `POST /invoices/{invoice_id}/process`, always pass both `invoice_id` and the stored original `file_name` so neither gets replaced by the server storage filename.

---

## 3. Return Schema & Real Example

Output conforms to [docs/DATA_CONTRACTS.md](../docs/DATA_CONTRACTS.md) §3 (`ExtractedInvoice` in [extraction/schema.py](../extraction/schema.py)).

- **Key fields covered by `field_confidence`, `grounding`, and `evidence`:** `invoice_number`, `vendor_gstin`, `po_number`, `total`.
- **Types:**
  - `field_confidence`: `dict[str, float]` (`0.0` to `1.0`)
  - `grounding`: `dict[str, bool]` (strict JSON booleans)
  - `evidence`: `dict[str, str | None]` (trimmed source line up to ~120 chars, or `null`)
  - Money fields (`unit_price`, `tax_rate`, `line_total`, `subtotal`, `tax_amount`, `total`): two-decimal strings, never floats
  - `line_items[].quantity`: plain numeric string without `.00` (e.g., `"50"`), or `null`
  - Missing fields: `null`

**Real cached output example (`data/invoices/invoice_0001.pdf`):**

```json
{
  "invoice_id": "INV-DEMO-0001",
  "file_name": "invoice_0001.pdf",
  "vendor_name": "Kaveri Industrial Components Pvt Ltd",
  "vendor_gstin": "29AXIHH2181SSZ2",
  "invoice_number": "KIC/2026/1001",
  "invoice_date": "2026-10-08",
  "due_date": "2026-11-07",
  "po_number": "PO-2026-0001",
  "line_items": [
    {
      "description": "Industrial Bearing 6205-2RS",
      "quantity": "50",
      "unit_price": "320.00",
      "tax_rate": "18.00",
      "line_total": "16000.00"
    }
  ],
  "subtotal": "16000.00",
  "tax_amount": "2880.00",
  "total": "18880.00",
  "bank_account_last4": "1488",
  "currency": "INR",
  "field_confidence": {
    "invoice_number": 1.0,
    "vendor_gstin": 1.0,
    "po_number": 1.0,
    "total": 1.0
  },
  "grounding": {
    "invoice_number": true,
    "vendor_gstin": true,
    "po_number": true,
    "total": true
  },
  "evidence": {
    "invoice_number": "Invoice No: KIC/2026/1001",
    "vendor_gstin": "GSTIN: 29AXIHH2181SSZ2",
    "po_number": "PO Number: PO-2026-0001",
    "total": "INR 18880.00"
  },
  "extraction_warnings": []
}
```

---

## 4. Failure Behaviour

- `extract_invoice()` **never raises** for expected failures (missing/unreadable PDF, LLM timeout/rate-limit/key error, malformed LLM output, or unexpected internal exceptions).
- On failure, it returns a contract-valid dict with:
  - Nullable extracted fields set to `null`, `line_items: []`, `currency: "INR"`
  - `field_confidence`: `0.0` for all 4 key fields
  - `grounding`: `false` for all 4 key fields
  - `evidence`: `null` for all 4 key fields
  - `extraction_warnings`: first entry starts with `"Extraction failed:"` followed by a safe short reason (no API keys or raw stack traces)
- **Important for C:** `backend/rules.py` `check_low_confidence()` skips fields whose value is `None`/empty, so a failure payload will not trigger `LOW_CONFIDENCE` via scores alone. Check `extraction_warnings[0].startswith("Extraction failed:")` in `/process` and route those invoices to `NEEDS_REVIEW` (or `PROCESSING_FAILED` per API contract).
- Failure payloads are **never cached**.

---

## 5. Confidence Rules

- Grounded key field found in source text → `field_confidence = 1.0`, `grounding = true`.
- Ungrounded or `null` key field → `field_confidence = 0.0`, `grounding = false`, `evidence = null`.
- No intermediate confidence scores are emitted; scanned OCR text is scored with the same binary rule as digital text (`1.0` or `0.0`).
- Person C's `backend/rules.py` uses `CONFIDENCE_THRESHOLD = Decimal("0.80")`, so `1.0` passes and `0.0` (when the field value is non-null) triggers `LOW_CONFIDENCE`.

---

## 6. Literal Extraction Rules

Person B never repairs, pads, normalizes, or recalculates extracted values:

- `invoice_0035.pdf`: `po_number` stays `null`, `field_confidence.po_number = 0.0`, `grounding.po_number = false`, `evidence.po_number = null`, with `"PO number is not printed on the invoice."` in `extraction_warnings`.
- `invoice_0038.pdf`: malformed 13-character GSTIN (`"27ABCDE1234F1"`) is preserved as printed.
- `invoice_0039.pdf`: printed total (`"11170.00"`) is preserved as printed without recalculating `subtotal + tax_amount`.

---

## 7. Cache Behaviour & Deployment Open Question

- **Location:** `data/cache/<sha256>.json` (resolved relative to repo root via `Path(__file__)`).
- **Cache key:** SHA-256 hex digest of the PDF file bytes.
- **Invalidation:** Each entry stores `meta` (`prompt_hash`, `model`, `ocr_version`). A change in prompt template, active model name, or `OCR_VERSION` (currently `"400-rgb-psm4"`) triggers a cache miss. Caller `invoice_id` and `file_name` are applied on cache hits.
- **Git status:** `data/cache/` is listed in `.gitignore` and is not committed to git.
- **Open question before deployment:** Because `data/cache/` is gitignored, a fresh Render cold start has an empty cache—calling `/process` on cold start will make live LLM calls and requires both `GEMINI_API_KEY` (or `GROQ_API_KEY`) and the `tesseract` binary installed in the container, unless demo cache files are seeded/warmed.

---

## 8. Local Setup

- **System binary (OCR):** `brew install tesseract` (macOS) or `tesseract-ocr` on Linux.
- **Python packages (from [requirements.txt](../requirements.txt)):**
  - `venv/bin/python -m pip install -r requirements.txt`
  - Extraction packages: `pymupdf>=1.24.0`, `pillow>=10.4.0`, `pytesseract>=0.3.13`, `pydantic>=2.0.0`, `python-dotenv>=1.0.0`, `google-genai>=1.0.0`, `groq>=0.11.0`.
- **Environment variables (`.env`):**
  - `LLM_PROVIDER=gemini` (or `groq`)
  - `GEMINI_API_KEY=<your key>` (or `GROQ_API_KEY=<your key>`)
- **Active Gemini model in [extraction/llm.py](../extraction/llm.py):** `GEMINI_MODEL = "gemini-3.5-flash-lite"`.

---

## 9. Tested Status

**Unit & data-generation tests (`venv/bin/python -m pytest -q`, zero LLM calls):**

```text
75 passed, 6 warnings in 5.46s
```

**Accuracy report ([extraction/accuracy_report.md](../extraction/accuracy_report.md), 40 invoices evaluated):**
*(Note: this report was generated before the Step 5b OCR update to `OCR_DPI = 400`, `--oem 3 --psm 4`, `OCR_VERSION = "400-rgb-psm4"`; a fresh 40-invoice re-run has not been executed yet.)*

| Field | Digital Invoices | Scanned Invoices (0024-0027) |
|---|---:|---:|
| `vendor_name` | 36/36 (100.0%) | 4/4 (100.0%) |
| `vendor_gstin` | 36/36 (100.0%) | 1/4 (25.0%) |
| `invoice_number` | 36/36 (100.0%) | 4/4 (100.0%) |
| `invoice_date` | 36/36 (100.0%) | 4/4 (100.0%) |
| `due_date` | 36/36 (100.0%) | 4/4 (100.0%) |
| `po_number` | 36/36 (100.0%) | 4/4 (100.0%) |
| `subtotal` | 36/36 (100.0%) | 4/4 (100.0%) |
| `tax_amount` | 36/36 (100.0%) | 4/4 (100.0%) |
| `total` | 36/36 (100.0%) | 4/4 (100.0%) |
| `currency` | 36/36 (100.0%) | 4/4 (100.0%) |
| `bank_account_last4` | 36/36 (100.0%) | 4/4 (100.0%) |
| `line_items_count` | 36/36 (100.0%) | 4/4 (100.0%) |
| `line_item.description` | 41/41 (100.0%) | 3/4 (75.0%) |
| `line_item.quantity` | 41/41 (100.0%) | 4/4 (100.0%) |
| `line_item.unit_price` | 41/41 (100.0%) | 4/4 (100.0%) |
| `line_item.tax_rate` | 41/41 (100.0%) | 4/4 (100.0%) |
| `line_item.line_total` | 41/41 (100.0%) | 4/4 (100.0%) |

| Key Field | `field_confidence` Match | `grounding` Match |
|---|---:|---:|
| `invoice_number` | 40/40 (100.0%) | 40/40 (100.0%) |
| `vendor_gstin` | 40/40 (100.0%) | 40/40 (100.0%) |
| `po_number` | 40/40 (100.0%) | 40/40 (100.0%) |
| `total` | 40/40 (100.0%) | 40/40 (100.0%) |

**Remaining wrong values in [extraction/accuracy_report.md](../extraction/accuracy_report.md):**

| File | Field | Extracted | Expected |
|---|---|---|---|
| `invoice_0025.pdf` | `vendor_gstin` | `"27VHYJC316400ZA"` | `"27VHYJC3164OOZA"` |
| `invoice_0026.pdf` | `vendor_gstin` | `"0O6GVIWV1 928XGZA"` | `"06GVIWV1928XGZA"` |
| `invoice_0027.pdf` | `vendor_gstin` | `"0SIUWRH5030ZLZP"` | `"09IUWRH5030ZLZP"` |
| `invoice_0027.pdf` | `line_items[0].description` | `"Thermal Barcode Label Roll (1000 pes)"` | `"Thermal Barcode Label Roll (1000 pcs)"` |

---

## 10. Known Limitations

- **Scanned GSTIN OCR misreads:** In [extraction/accuracy_report.md](../extraction/accuracy_report.md), scanned invoices `0025`, `0026`, and `0027` had Tesseract GSTIN misreads (`"27VHYJC316400ZA"`, `"0O6GVIWV1 928XGZA"`, `"0SIUWRH5030ZLZP"`). In offline probing after Step 5b (`400_rgb_psm4`), `0026` GSTIN and `0027` `"1000 pcs"` matched in OCR text, while `0025` (`00` vs `OO`) and `0027` (`OS` vs `09`) still misread.
  - **Impact on C's rules:** `GSTIN_FORMAT` will flag any misread GSTIN that violates the 15-character regex; `VENDOR_UNKNOWN` still passes when `find_vendor()` falls back to exact normalized `vendor_name` (which scored `4/4` on scans).
- **`invoice_0027` description:** `accuracy_report.md` lists `"Thermal Barcode Label Roll (1000 pes)"` vs `"1000 pcs"`. C's `match_po_line()` uses `SequenceMatcher` with threshold `0.72` (so a 1-character typo still matches), and Step 5b's `400_rgb_psm4` read `"1000 pcs"` in offline probing.
- **Free-tier Gemini rate limits:** Uncached live extraction requires pacing (`extraction/evaluate.py` defaults to a 6-second sleep between uncached LLM calls).
- **Grounding ≠ correctness:** `grounding: true` only proves the extracted string appears in the PDF/OCR text; it does not prove semantic or mathematical validity (and OCR misreads present in the OCR text still ground as `true`).

---

## 11. `extraction/summaries.py` — NOT YET IMPLEMENTED

`extraction/summaries.py` is **NOT YET IMPLEMENTED**. Planned signatures and contract:

- `summarize_case(invoice: dict, decision: dict) -> str`
- `draft_vendor_email(invoice: dict, decision: dict) -> str` (first line `"Subject: ..."`, blank line, body)
- `draft_approver_reminder(invoice: dict, decision: dict | None = None) -> str`

All three functions will never raise and will fall back to deterministic templates if the LLM is unavailable or invents unsupported numbers.

---

## 12. Action Items for Person C

1. Pass both `invoice_id` and original `file_name` from `POST /invoices/{invoice_id}/process` into `extract_invoice(stored_path, invoice_id=..., file_name=...)`.
2. Update `ExtractionPayload.evidence` in `backend/models.py` from `dict[str, str]` to `dict[str, Optional[str]]` so `null` evidence (such as `po_number: null` on `invoice_0035.json`) validates cleanly.
3. Check `extraction_warnings[0].startswith("Extraction failed:")` in `/process` and route failed extractions to `NEEDS_REVIEW` (or `PROCESSING_FAILED`) instead of letting `check_low_confidence()` skip `null` fields.
4. Confirm with the team how `data/cache/` (gitignored) should be populated or warmed for deployed cold starts.
5. Wrap calls to `extraction/summaries.py` (`summarize_case`, `draft_vendor_email`, `draft_approver_reminder`) in `try/except` with template fallbacks once implemented.

---

## 13. Changes Since Last Update

- **2026-12-04:** Added `extract_invoice()` with SHA-256 + `OCR_VERSION` caching, `grounding.py`, `evaluate.py` (40-invoice baseline run), and Step 5b OCR update (`400` DPI + `--oem 3 --psm 4`), with 75/75 pytest passing and `summaries.py` still pending.
