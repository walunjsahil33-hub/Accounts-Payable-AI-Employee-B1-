# Project Context — Accounts Payable AI Employee

> Grounded in `docs/reference/AP_Build_Plan_B1.pdf`, `docs/reference/AP_Roles_Detailed.pdf`, and `docs/reference/ContextAP.pdf`.

---

## 1. Problem Statement

In a typical mid-sized company, Accounts Payable (AP) staff manually process supplier invoices arriving by email or PDF:

1. Re-keying invoice header and line-item fields from mixed PDFs and scans into spreadsheets/ERPs.
2. Checking vendor master details, GSTIN format, and duplicate submissions manually.
3. Matching invoices line-by-line against Purchase Orders (POs) and Goods Receipt Notes (GRNs).
4. Investigating mismatches (price differences, excess billed quantities, missing POs, arithmetic errors) and chasing buyers, approvers, and vendors over email or chat.
5. Routing approvals and tracking payment due dates (including statutory timelines for MSME vendors).

Existing tools typically automate only one piece:
- **OCR tools** read text but do not make validation decisions or investigate exceptions.
- **Accounting/ERP software** handles clean invoices but leaves exception investigation, explanations, and vendor chasing to humans.
- **Enterprise AP platforms** are expensive and heavy to configure.

---

## 2. Solution & Objectives

The **Accounts Payable AI Employee** automates the end-to-end AP workflow from invoice intake to payment readiness under one strict rule:

> **AI reads. Python decides. Humans judge. Every step is explained.**

### Primary Objectives
1. **End-to-End Automation:** Process supplier invoice PDFs (digital and scanned) into structured data, deterministic decisions, and payment-ready records.
2. **Deterministic & Auditable Decisions:** Enforce all financial checks in plain Python (`AUTO_APPROVE`, `FLAG`, `REJECT`) so identical inputs always yield identical, traceable outcomes.
3. **Human-in-the-Loop Exception Handling:** Present only exceptions (`NEEDS_REVIEW`) to human reviewers with side-by-side PO/GRN context, plain-English explanations, and pre-drafted vendor emails.
4. **Transparent Operational Metrics:** Track processed volume, auto-approved percentage, money protected from duplicates/overbilling, and editable hours-saved estimates.
5. **Hackathon-Ready Reproducibility:** Run cleanly on a 40-invoice synthetic Indian business dataset with cached AI extractions, automated pytest/Keploy suites, n8n email intake, and hosted deployment.

---

## 3. End-to-End Workflow

1. **Receive:** Supplier invoice PDF arrives via Streamlit upload or n8n IMAP email trigger (`POST /invoices/upload`).
2. **Read (AI):** PyMuPDF extracts embedded text; if `< 50` non-whitespace characters, Tesseract OCR reads rendered page images. An LLM (Gemini or Groq) structures the text into JSON, validated with Pydantic and checked for source grounding (`extraction/`).
3. **Check & Match (Python):** Backend loads vendor, PO, and receipt records from SQLite and executes 10 deterministic rules: confidence, vendor existence, GSTIN format, exact/possible duplicate, PO match, 2% price tolerance, quantity vs. receipt/PO, invoice math, and bank suffix (`backend/`).
4. **Decide (Python):** Decision engine classifies the invoice as `AUTO_APPROVE`, `FLAG`, or `REJECT`.
5. **Route & Schedule (Python):** Assigns approver by invoice total slab (unless rejected) and computes recommended payment date (2 days before `due_date`, never in the past; MSME vendors are flagged; the 45-day legal deadline date is not calculated yet).
6. **Explain & Draft (AI):** For `FLAG` or `REJECT`, AI generates a 2–3 sentence reviewer summary and a polite vendor email draft (with deterministic template fallbacks).
7. **Judge (Human):** Flagged (`NEEDS_REVIEW`) invoices appear in the Streamlit Review Queue where a human clicks **Approve**, **Reject**, or **Send Email to Vendor (simulated)**.
8. **Audit:** Every step logs an immutable entry (`system`, `ai`, `human:<name>`) to `audit_log`.

---

## 4. Scope & Boundaries

### In Scope (Core & Should-Have)
- Synthetic Indian AP dataset: 12 fictional vendors (10 registered, 2 unknown), ~40 POs, corresponding receipts, 40 invoice PDFs across 3 ReportLab layouts (including 4 scanned PDFs).
- PDF text extraction + Tesseract OCR fallback + Gemini/Groq structured extraction + SHA-256 caching.
- 10 deterministic validation rules and 3-way matching (`2%` inclusive price tolerance).
- SQLite persistence, FastAPI REST endpoints (`/docs`), approval routing, payment scheduling, and append-only audit log.
- 4-page Streamlit UI (Upload, Review Queue, Dashboard, Audit Trail) + `mock_api.py` switch.
- Thin `n8n` email trigger workflow (`n8n/workflow.json`).
- `pytest` unit/end-to-end suites and Keploy API test recording.

### Out of Scope / Deferred (Bonus / Phase 2)
- Real ERP integration (Tally, Zoho Books, SAP), real bank payment execution, or real email sending.
- Live government GST portal verification, TDS deduction, or GST input-credit filing reconciliation.
- Optional bonus items only if core freezes on schedule: Crustdata/Olostep online vendor lookup, Hindi email translation, outgoing billing pre-send check.

---

## 5. Known Limitations & Unconfirmed Business Assumptions

1. **Synthetic Data Only:** All vendors, GSTINs, bank details, POs, and invoices are fictional.
2. **GSTIN Validation Scope:** Regex validation (`^[0-3][0-9][A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`) checks 15-character structure only. It does **not** verify checksum authenticity or active GST registration.
3. **Approval Thresholds (Project Assumption):**
   - Up to Rs 50,000 → `AP Executive`
   - Rs 50,001 to Rs 2,00,000 → `Finance Manager`
   - Above Rs 2,00,000 → `Finance Head`
   *(Requires stakeholder confirmation for production use.)*
4. **MSME 45-Day Rule (Requires Finance Confirmation):** MSME vendors are flagged; the 45-day legal deadline date is not calculated yet (referencing Income Tax Act Section 43B(h) note in `ContextAP.pdf`). Must be confirmed with a qualified finance professional before claiming legal compliance.
5. **Time-Saved Estimates:** Dashboard hours-saved defaults (`7 min` per clean invoice, `45 min` per exception manually vs `5 min` per flagged review) are planning assumptions from `ContextAP.pdf` and must remain visibly labeled and editable in the UI.
