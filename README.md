# Accounts Payable AI Employee
frontend : https://ap-ai-employee.streamlit.app/

backend  : https://accounts-payable-ai-employee-b1.onrender.com/

An educational team project that automates a synthetic accounts-payable workflow: invoice intake, data extraction, deterministic validation, exception routing, human review, payment scheduling simulation, and audit history.

> **Core principle:** AI reads. Python decides. Humans judge. Every step is explained.

This repository is a prototype for demonstration and learning. It is not production accounting software and must use fictional data only.

## 1. What the system does

1. Accepts an invoice PDF.
2. Extracts invoice fields using PDF text extraction and OCR/AI where needed.
3. Validates the extracted fields against vendor, purchase-order, and goods-receipt records.
4. Applies deterministic Python rules and produces `AUTO_APPROVE`, `FLAG`, or `REJECT`.
5. Explains the decision and identifies the required human action.
6. Allows an authorized reviewer to record a review decision.
7. Simulates payment scheduling and vendor-email sending.
8. Records processing, review, and simulated actions in an audit log.

The AI is not the financial decision-maker. If extraction fails or a field is uncertain, the system must expose that uncertainty instead of inventing a value.

## 2. Demo scope and expected distribution

The current agreed demo dataset contains **40 invoices**:

| Expected decision | Count |
|---|---:|
| `AUTO_APPROVE` | 28 |
| `FLAG` | 11 |
| `REJECT` | 1 |
| **Total** | **40** |

This distribution must agree across generated ground truth, backend results, dashboard metrics, accuracy reports, and the presentation.

## 3. Technology stack

- Python
- FastAPI
- SQLite
- Streamlit
- PyMuPDF and Tesseract OCR
- Gemini or Groq through a controlled extraction adapter
- Faker and ReportLab for synthetic data and PDF generation
- n8n for optional workflow orchestration
- pytest and Keploy for testing
- Render and Streamlit Community Cloud for demonstration deployment

The exact dependency versions belong in `requirements.txt` and should be pinned/verified by the team.

## 4. Repository layout

```text
.
├── .agents/
│   └── skills/
├── backend/
│   └── AGENTS.md
├── data/
├── docs/
│   ├── API_CONTRACTS.md
│   ├── DATA_CONTRACTS.md
│   ├── PROJECT_CONTEXT.md
│   ├── ARCHITECTURE.md
│   ├── IMPLEMENTATION_PLAN.md
│   └── TESTING_STRATEGY.md
├── extraction/
│   └── AGENTS.md
├── generator/
│   └── AGENTS.md
├── n8n/
├── tests/
├── ui/
│   └── AGENTS.md
├── .env.example
├── .gitignore
├── AGENTS.md
└── requirements.txt
```

Some planning documents may be added during the documentation phase. Do not assume a listed file exists until it is present in the repository.

## 5. Team ownership

| Person | Main responsibility |
|---|---|
| A | Synthetic data, vendors, POs, receipts, invoice PDFs, ground truth, generation tests |
| B | PDF/OCR extraction, AI extraction, schema validation, evidence and explanations |
| C | Database, deterministic rules, decisions, review workflow, payment schedule, audit, FastAPI |
| D | Streamlit UI, n8n integration, deployment, demo |

Role-specific instructions are in `generator/AGENTS.md`, `extraction/AGENTS.md`, `backend/AGENTS.md`, and `ui/AGENTS.md`.

## 6. Setup

### Prerequisites

- A supported Python 3 version installed.
- Git.
- Tesseract OCR installed and available on PATH if OCR is required.
- An API key for the selected LLM provider only if the AI extraction path is enabled.

### Clone and enter the repository

```bash
git clone https://github.com/walunjsahil33-hub/Accounts-Payable-AI-Employee-B1-.git
cd Accounts-Payable-AI-Employee-B1-
```

### Create and activate a virtual environment

Windows PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Configure environment

Copy `.env.example` to `.env` and fill only the values required by your local setup.

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

macOS/Linux:

```bash
cp .env.example .env
```

Never commit `.env`. Do not place real invoice data, credentials, or real bank details in this project.

## 7. Running the project

### Run locally

1. **Start the FastAPI backend:**

```powershell
.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000
```

- Health check: `http://127.0.0.1:8000/health` (auto-initializes SQLite and seeds the 10 vendors, 40 POs, 45 PO lines, and 45 receipt rows when empty).
- OpenAPI docs: `http://127.0.0.1:8000/docs`.

2. **Start the Streamlit frontend (second terminal):**

```powershell
.venv\Scripts\streamlit.exe run ui/app.py
```

Set `USE_MOCK=False` and `API_URL=http://127.0.0.1:8000` in `.env` to connect to the local backend, or `USE_MOCK=True` for offline UI demo mode.

3. **Run ground-truth evaluation (isolated temp DB, real `data/ap_employee.db` untouched):**

```powershell
.venv\Scripts\python.exe -m backend.eval_ground_truth
```

4. **Reset or regenerate the synthetic demo dataset (`seed 42`):**

```powershell
.venv\Scripts\python.exe -m generator.reset_demo
```

`generator/reset_demo.py` deletes only explicitly designated demo artifacts/DBs before regenerating the 40 synthetic PDFs, CSVs, and truth files.

### Run with Docker (Backend)

A root [Dockerfile](Dockerfile) (`python:3.12-slim` + `tesseract-ocr`) and [.dockerignore](.dockerignore) are provided:

```bash
docker build -t ap-ai-employee .
docker run --rm -p 8000:8000 -e GEMINI_API_KEY="your-key" -e PORT=8000 ap-ai-employee
```

### Deploy Backend to Render

1. Create a **New Web Service** on Render connected to this GitHub repository.
2. Select **Docker** runtime (uses the root `Dockerfile`).
3. **Attach a Render Persistent Disk (required for durable SQLite + PDFs):**
   - **Mount Path:** `/var/data`
   - **Instance Count / Scaling:** **1 instance (single worker)** — SQLite is file-based and must not be shared across multiple concurrent instances.
4. Configure environment variables in Render:
   - `GEMINI_API_KEY`: your Gemini API key (never commit real keys).
   - `LLM_PROVIDER`: `gemini` (default).
   - `DATABASE_PATH`: `/var/data/ap_employee.db` (persistent SQLite file on the mounted disk).
   - `UPLOAD_DIR`: `/var/data/uploads` (persistent uploaded PDFs on the mounted disk).
5. Verify `<render-url>/health` returns `{"status":"ok","database":"connected","vendors_loaded":10}` and `<render-url>/docs` loads.
6. **Persistence Warning (Ephemeral vs Persistent Storage):** The `Dockerfile` defaults (`DATABASE_PATH=/tmp/ap_employee.db`, `UPLOAD_DIR=/tmp/uploads`) are intended for stateless local container runs only. Persistence is **not guaranteed** on ephemeral `/tmp` storage—container restarts, idle spin-downs, or redeploys wipe `/tmp`, causing `backend/main.py` to reinitialize an empty database with the 10 seeded vendors while prior invoices disappear. Use `/var/data/...` on a mounted Render Persistent Disk (single instance) or migrate to an external managed database for durable state.
7. **Security Notice:** Current FastAPI endpoints have **no authentication or authorization checks**. In particular, `POST /invoices/{id}/review` accepts an unauthenticated, caller-supplied `reviewer` string with no identity verification or role enforcement, making the current approval endpoint suitable **only for a synthetic demonstration**. Never upload real vendor or financial documents, and add authentication and role-based access control before any non-demo exposure.

## 8. Testing

The project uses pytest for unit, regression, API, and end-to-end tests:

```powershell
.venv\Scripts\pytest.exe -v
```

Targeted suites cover:
- Synthetic data generation (`tests/test_data_generation.py`)
- PDF/OCR extraction, grounding, summaries, and evaluation (`tests/test_invoice_extraction.py`, `tests/test_extract_invoice.py`, `tests/test_summaries.py`, `tests/test_evaluate.py`)
- Financial rule fixes & policy boundaries (`tests/test_rules_fixes.py`, `tests/test_rules.py`)
- Processor summary persistence & repeat `/process` (`tests/test_processor_and_repeat_process.py`)
- FastAPI endpoint contracts (`tests/test_api.py`) and 40-invoice ground-truth E2E flow (`tests/test_end_to_end.py`)

Note: Tests use isolated temporary SQLite databases and upload directories via `tests/conftest.py` and never mutate `data/ap_employee.db`. Local OCR tests require the `tesseract` executable on `PATH` (automatically installed inside the Docker image).

## 9. Important business-rule limitations

- GSTIN checking is regex/format validation only, not government-registry verification.
- A 2% price variance is the current project assumption; exactly 2% is within tolerance.
- Approval thresholds are demonstration assumptions, not a statement of any real company's policy.
- MSME vendors are flagged; the 45-day legal deadline date is not calculated yet (statutory payment deadlines also require finance/legal confirmation and reliable vendor metadata before they can be treated as authoritative).
- Payment scheduling and email sending are simulations. No real funds are transferred and no real email is sent.

## 10. Security and data policy

**Use fictional data only.** Never commit real invoices, real vendor records, real GSTINs, bank account numbers, API keys, passwords, or other sensitive information.

Uploaded PDFs are untrusted. The backend must enforce file type and size checks, generate safe storage names, and avoid exposing local file paths.

## 11. Project status

This README is the project-level guide. The API and data contracts are the authoritative shared implementation interfaces. If code and contract documents disagree, raise the mismatch and resolve it with the team before changing shared behavior.

## 12. Known limitations

- **Scanned test invoices:** Three scanned test invoices (`0025`, `0026`, and `0027`) are intentionally blurry, so the system sends them to human review instead of auto-approving them. That is the safe behaviour, and it means the demo shows **25 auto-approved / 14 for review / 1 rejected** rather than `28 / 11 / 1`.
- **Free hosting cold start:** The free Render backend server goes to sleep when idle, so the very first request after a pause can take about a minute to wake up.
- **Database resets on restart:** On the free Render tier without persistent disk storage, the backend database resets whenever the server restarts, so uploaded demo invoices disappear until you process them again.
- **Past sample dates:** The sample invoices are dated in the past, so many show as overdue when checked against today's date.
- **Demo-only API security:** The demo API has no login; it is for demonstration only and would need authentication (such as an API key) and a real database for production use.
