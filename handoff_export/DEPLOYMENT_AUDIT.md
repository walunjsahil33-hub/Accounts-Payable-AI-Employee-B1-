# Deployment & Configuration Audit

**Audit Date:** 2026-12-06  
**Repository:** `Accounts-Payable-AI-Employee-B1-` (`origin`: `https://github.com/walunjsahil33-hub/Accounts-Payable-AI-Employee-B1-.git`)  
**Audited Commit (`HEAD` on `main`):** `7f418bf` (`fix: enforce approval gating and persistent storage`)  
**Inputs Provided:**
- `RENDER_BACKEND_URL` = `NONE` (placeholder not filled in; live HTTP GET checks skipped)
- `STREAMLIT_CLOUD_URL` = `NONE` (placeholder not filled in; live HTTP GET check skipped)
- `N8N_URL` = `NONE` (placeholder not filled in)

---

## 1. PROJECT SNAPSHOT

### Git Remotes, Status & Branches
- **Remotes (`git remote -v`):**
  - `origin  https://github.com/walunjsahil33-hub/Accounts-Payable-AI-Employee-B1-.git (fetch)`
  - `origin  https://github.com/walunjsahil33-hub/Accounts-Payable-AI-Employee-B1-.git (push)`
- **Current branch:** `main`
- **Working tree (`git status --short`):** clean (no uncommitted modifications)
- **All branches (`git branch -a`):**
  - Local: `finalsahil`, `frontend`, `homingo`, `* main`, `sahil`, `sahilnew`, `uiImprovement`
  - Remote: `remotes/origin/HEAD -> origin/main`, `origin/a-data`, `origin/b-ai`, `origin/b-extraction`, `origin/c-backend`, `origin/frontend`, `origin/main`, `origin/sahil`, `origin/sahilnew`, `origin/uiImprovement`

### Last 15 Commits (`git log --oneline --all -15 --decorate`)
```text
7f418bf (HEAD -> main, origin/main, origin/HEAD, homingo) fix: enforce approval gating and persistent storage
986ec8f (finalsahil) release: complete backend fixes, tests, and deployment setup
42da49e security: remove exposed API key from example config
c7ab486 Merge pull request #15 from walunjsahil33-hub/uiImprovement
768c3d2 (origin/uiImprovement, uiImprovement) ui
875d1f3 refactor: redesign upload and review queue UI layouts with component helpers
e4b5561 refactor: update UI pages for review queue and audit trail to improve styling and layout
c2dbc30 feat: add hero and shield SVG assets and redesign upload and dashboard UI pages
b160156 refactor: extract UI styles and navigation into shared theme module
493232b Update and rename baton-pass/person c to a to baton-passperson c to a
33933a3 Merge pull request #14 from Soumiya-33/c-backend
9a00336 Return summary_text/email_draft; APPROVE -> PAID_SCHEDULED
dcef720 (origin/sahilnew, sahilnew) Update review process and deployment instructions
83dff6f Create person c to a
9f8c5c8 Create person c status
```

### Branch Inventory & Merge Status
| Branch | Last Commit | Date | Author | Merged into `main`? |
|---|---|---|---|---|
| `main` / `origin/main` | `7f418bf` | 2026-12-06 14:10:46 +0530 | attu1409py | Current `HEAD` |
| `homingo` | `7f418bf` | 2026-12-06 14:10:46 +0530 | attu1409py | Yes (same commit as `main`) |
| `finalsahil` | `986ec8f` | 2026-12-06 12:26:58 +0530 | attu1409py | Yes (ancestor of `7f418bf`) |
| `uiImprovement` / `origin/uiImprovement` | `768c3d2` | 2026-12-05 20:33:35 +0530 | Sahil Walunj | Yes (via PR `#15` `c7ab486`) |
| `sahilnew` / `origin/sahilnew` | `dcef720` | 2026-12-05 16:26:56 +0530 | Soumiya sunilkumar. | Yes (via PR `#14` `33933a3`) |
| `sahil` / `origin/sahil` | `8ff8012` | 2026-12-05 14:00:47 +0530 | Sahil Walunj | Yes |
| `origin/b-extraction` | `3a8a0a0` | 2026-12-04 21:44:25 +0530 | Akshya Srinivasan | Yes |
| `origin/c-backend` | `0b90b01` | 2026-12-04 19:17:47 +0530 | Soumiya sunilkumar. | **No** (`--no-merged`, older fork merge PR `#9`; superseded by PR `#14` + `7f418bf`) |
| `frontend` / `origin/frontend` | `79be9a1` | 2026-12-04 18:21:49 +0530 | Akshya Srinivasan | Yes |
| `origin/a-data` | `9d40f08` | 2026-12-02 01:00:39 +0530 | attu1409py | Yes |
| `origin/b-ai` | `d06ab12` | 2026-12-01 15:30:57 +0530 | attu1409py | Yes |

### Where Newest Code Lives vs Deployment Config
- **Newest `backend/` code:** **`main`** (`7f418bf`, `2026-12-06 14:10:46 +0530`, `attu1409py` — adds approval-tier gating and `resolve_storage_path` for persistent `/var/data` storage).
- **Newest `ui/` code:** **`main`** (`768c3d2` merged via PR `#15` `c7ab486` — redesigned multi-page UI with `ui/theme.py`, SVGs, and plain-English labels).
- **Deploy configuration found:** Only `Dockerfile` and `.dockerignore` exist on `main` (and `homingo`/`finalsahil`). There is **no `render.yaml` and no `Procfile`**. `README.md:196-205` instructs deploying from the GitHub repo using Docker runtime. If Render and Streamlit Community Cloud both deploy from **`main`**, they deploy the newest `backend/` and `ui/`. If either service is pointed at `uiImprovement`, `sahilnew`, `frontend`, or `c-backend`, it will deploy stale code missing either backend fixes or UI redesign.

### Branch Collisions (`git diff --stat main <branch>`)
| Branch vs `main` | Files Differing in `backend/`, `ui/`, `n8n/`, `requirements*.txt`, `.env.example`, `.gitignore` | One-line Explanation |
|---|---|---|
| `finalsahil` | `backend/db.py`, `backend/main.py`, `backend/services/processor.py` (3 files, +23/-84) | Missing `7f418bf` approval gating (`FINANCE_MANAGER`/`FINANCE_HEAD` -> `NEEDS_REVIEW`) and `resolve_storage_path()`. |
| `uiImprovement` | `.env.example`, `backend/db.py`, `backend/main.py`, `backend/rules.py`, `backend/services/processor.py` (5 files) + deletes `Dockerfile`, `.dockerignore` | Branched before `986ec8f` & `7f418bf`; lacks Docker setup, rules/tolerance fixes, and approval gating, while holding the same `ui/` as `main`. |
| `sahilnew` | `.env.example`, `backend/db.py`, `backend/main.py`, `backend/rules.py`, `backend/services/processor.py`, `ui/.streamlit/config.toml`, `ui/app.py`, `ui/labels.py`, `ui/pages/*`, `ui/theme.py`, `ui/assets/*` | Pre-redesign `ui/` and pre-`986ec8f` `backend/` (`main` has both PR `#14` and PR `#15` merged cleanly). |
| `sahil` | 17 files across `.env.example`, `backend/*`, `ui/*` | Older snapshot missing `eval_ground_truth.py`, backend fixes, and redesigned `ui/`. |
| `origin/c-backend` | 21 files across `.env.example`, `backend/*`, `requirements.txt`, `ui/*` | Unmerged older `c-backend` branch (`0b90b01`) superseded by PR `#14` (`33933a3`), lacking `summaries`, `eval_ground_truth`, `7f418bf`, and redesigned `ui/`. |
| `frontend`, `origin/b-extraction`, `origin/a-data`, `origin/b-ai` | 29–33 files (most of `backend/` & redesigned `ui/` absent) | Historical role-milestone branches already merged earlier; no `n8n/` exists on any branch. |
| `n8n/` | Absent on **all** branches | `git log --all --stat -- '*n8n*'` returns empty; no `n8n/workflow.json` exists in git. |

---

## 2. EVERY ADDRESS / HOST / PORT REFERENCE (THE LOCALHOST AUDIT)

Scanned entire repository excluding `.venv`, `.git`, `__pycache__`, `.pytest_cache`, `node_modules`.

| File | Line | Text | Verdict |
|---|---:|---|---|
| `ui/api_client.py` | 27 | `DEFAULT_API_URL = "http://localhost:8000"` | `LOCAL-ONLY-OK` (dev fallback if `API_URL` env is unset; breaks hosted UI if `API_URL` is omitted from Streamlit Secrets) |
| `Dockerfile` | 16 | `CMD uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}` | `OK` (binds `0.0.0.0` and reads `$PORT`) |
| `.env.example` | 7 | `API_URL=http://localhost:8000` | `LOCAL-ONLY-OK` (example template for local dev) |
| `.env` (untracked) | 7 | `API_URL=http://127.0.0.1:8000` | `LOCAL-ONLY-OK` (local-only file ignored by `.gitignore`) |
| `README.md` | 105 | `git clone https://github.com/walunjsahil33-hub/Accounts-Payable-AI-Employee-B1-.git` | `DOC-ONLY` |
| `README.md` | 157 | `.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000` | `DOC-ONLY` |
| `README.md` | 160 | ``- Health check: `http://127.0.0.1:8000/health` ...`` | `DOC-ONLY` |
| `README.md` | 161 | ``- OpenAPI docs: `http://127.0.0.1:8000/docs`.`` | `DOC-ONLY` |
| `README.md` | 169 | ``Set `USE_MOCK=False` and `API_URL=http://127.0.0.1:8000` in `.env`...`` | `DOC-ONLY` |
| `docs/API_CONTRACTS.md` | 5 | ``Base URL for local development: `http://127.0.0.1:8000` `` | `DOC-ONLY` |
| `ui/AGENTS.md` | 185 | `API_URL=http://localhost:8000` | `DOC-ONLY` |
| `baton-pass/person C to D` | 190 | `Base URL: http://127.0.0.1:8000. Use /docs to try every endpoint.` | `DOC-ONLY` |
| `baton-passperson c to a` | 12 | `CMD uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}` | `DOC-ONLY` |
| `docs/archive/legacy-role-instructions/AGENTS.md Person D Screens, Automation & Demo.txt` | 185 | `API_URL=http://localhost:8000` | `DOC-ONLY` |
| `ui/assets/hero_invoice.svg`, `shield_check.svg` | 1 | `xmlns="http://www.w3.org/2000/svg"` | `DOC-ONLY` (XML namespace URI) |
| `.gitignore` | 108, 115, 191, 199, 204 | Template comments linking Poetry/PDM/JetBrains/Abstra/VSCode docs | `DOC-ONLY` |
| `n8n/workflow.json` | — | *File does not exist in repo* | Missing deliverable |
| `tests/` | — | No `localhost`, `127.0.0.1`, `/Users/`, or `C:\` hits (`TestClient` used in-process) | Clean |

**Summary:** Zero `/Users/` or `C:\` absolute paths and zero `ngrok` / hardcoded `onrender.com` / `streamlit.app` literals exist in runtime code. The only host dependency risk in code is `DEFAULT_API_URL = "http://localhost:8000"` in `ui/api_client.py:27` if `API_URL` is missing or failed to load in Streamlit Cloud.

---

## 3. CONFIGURATION MAP (NAMES ONLY, MASKED VALUES)

### Environment Variables Read by Code
| Variable | `file:line` | Component | Default in Code | In `.env.example`? | In local `.env`? (Masked if secret) |
|---|---|---|---|---|---|
| `API_URL` | `ui/api_client.py:38` | `ui` | `"http://localhost:8000"` | Yes | Yes (`http://127.0.0.1:8000`) |
| `USE_MOCK` | `ui/api_client.py:32` | `ui` | `"True"` | Yes (`False`) | Yes (`False`) |
| `DEBUG_UI` | `ui/app.py:25` | `ui` | `None` (falsy) | No | No |
| `DATABASE_PATH` | `backend/db.py:23`, `generator/reset_demo.py:82` | `backend` / `generator` | `BASE_DIR / "data" / "ap_employee.db"` (`Dockerfile`: `/tmp/ap_employee.db`) | Yes | Yes (`data/ap_employee.db`) |
| `UPLOAD_DIR` | `backend/main.py:71` | `backend` | `BASE_DIR / "backend" / "uploads"` (`Dockerfile`: `/tmp/uploads`) | No | No |
| `MAX_UPLOAD_SIZE` | `backend/main.py:75` | `backend` | `10485760` (`10 * 1024 * 1024`) | No | No |
| `CONFIDENCE_THRESHOLD` | `backend/rules.py:7` | `backend` | `"0.80"` | No | No |
| `AP_EXECUTIVE_MAX` | `backend/routing.py:7` | `backend` | `"50000.00"` | No | No |
| `FINANCE_MANAGER_MAX` | `backend/routing.py:8` | `backend` | `"200000.00"` | No | No |
| `DISABLE_SUMMARIES` | `backend/services/processor.py:19`, `backend/eval_ground_truth.py:16` | `backend` | `None` (enabled unless `"1"`) | No | No |
| `USE_GROUND_TRUTH_STUB` | `backend/services/extraction_adapter.py:59` | `backend` | `None` (disabled) | No | No |
| `LLM_PROVIDER` | `extraction/llm.py:227`, `reader.py:204`, `summaries.py:105` | `extraction` | `"gemini"` | Yes (`gemini`) | Yes (`gemini`) |
| `GEMINI_API_KEY` | `extraction/llm.py:230` | `extraction` | `""` (raises `MISSING_API_KEY`) | Yes (`""`) | Yes (`AQ.A****`) |
| `GROQ_API_KEY` | `extraction/llm.py:240` | `extraction` | `""` (raises `MISSING_API_KEY`) | Yes (`""`) | Yes (`<empty>`) |
| `PORT` | `Dockerfile:16` | `backend` (container) | `8000` (`${PORT:-8000}`) | No | No |

### How UI Reads `API_URL` & `USE_MOCK` on Streamlit Community Cloud
- `ui/api_client.py:22-23` runs `load_dotenv(PROJECT_ROOT / ".env")` (safe no-op when `.env` is absent on Streamlit Cloud), then `is_mock_mode()` (`line 32`) and `get_api_url()` (`line 38`) read **`os.getenv("USE_MOCK", "True")`** and **`os.getenv("API_URL", DEFAULT_API_URL)`**. It **never reads `st.secrets` directly**.
- **Will it work on Streamlit Community Cloud?** **YES, ONLY IF configured carefully as top-level quoted strings.**  
  - Verified directly from `streamlit.web.bootstrap:251` and `streamlit.runtime.secrets.Secrets._maybe_set_environment_variable`: Streamlit parses `secrets.toml` at startup and promotes top-level entries to `os.environ` **only when `type(value) in {str, int, float}`**.
  - **Two silent failure traps:**
    1. If someone enters TOML boolean `USE_MOCK = false` (unquoted), `type(False)` is `bool`, so Streamlit **does NOT set `os.environ["USE_MOCK"]`**. `os.getenv("USE_MOCK", "True")` then defaults to `"True"` and runs the UI in offline Mock Mode! It **must** be quoted: `USE_MOCK = "False"`.
    2. If someone places `API_URL` or `USE_MOCK` under a `[section]` header in Secrets, nested dicts are not promoted to `os.environ`, causing `API_URL` to fall back to `http://localhost:8000`.

### LLM Keys in UI / n8n & Backend Config Answers
- **Does `ui/` or `n8n` contain/use `GEMINI_API_KEY` or `GROQ_API_KEY`?** **No.** Neither key appears anywhere in `ui/`, and `n8n/` does not exist.
- **Does backend read `DATABASE_PATH`, `UPLOAD_DIR`, `GEMINI_API_KEY`, `LLM_PROVIDER`, `CONFIDENCE_THRESHOLD`, `PORT`?**
  - `DATABASE_PATH`: Yes (`backend/db.py:22-25`, default `data/ap_employee.db`; `Dockerfile:13` sets `/tmp/ap_employee.db`).
  - `UPLOAD_DIR`: Yes (`backend/main.py:71`, default `backend/uploads`; `Dockerfile:14` sets `/tmp/uploads`).
  - `GEMINI_API_KEY`: Yes (`extraction/llm.py:230`, default `""`).
  - `LLM_PROVIDER`: Yes (`extraction/llm.py:227`, default `"gemini"`).
  - `CONFIDENCE_THRESHOLD`: Yes (`backend/rules.py:7`, default `Decimal("0.80")`).
  - `PORT`: Yes in `Dockerfile:16` (`--port ${PORT:-8000}`); not read in Python code itself.

---

## 4. SECRET SAFETY

- **Is `.env` in `.gitignore`?** Yes (`.gitignore:153` and `.gitignore:230`).
- **`git check-ignore -v .env` output:** `.gitignore:230:.env	.env` (confirmed ignored).
- **Tracked files & git history scan (`AQ.`, `AIza`, `gsk_`, `sk-` across all 75 commits):**
  - `AIza`: **0 hits** across all commits and tracked files.
  - `gsk_`: **0 hits** across all commits and tracked files.
  - `AQ.`: **1 hit** (`d06ab128651cb7fa30272588083b63ecad46d029`, `docs/reference/AP_Roles_Detailed.pdf`). PyMuPDF text extraction confirmed `"AQ."` does **not** appear in extracted PDF text — it was a raw compressed binary stream match (false positive).
  - **All `.env.example` revisions (`d06ab12`, `42da49e`):** both contain only empty values (`GEMINI_API_KEY=` / `GEMINI_API_KEY=""`). Note that commit `42da49e` is titled `security: remove exposed API key from example config`, suggesting a key may have existed in an earlier squashed/rebased commit prior to PR `#15` or outside reachable refs; rotating any key ever pasted during PR prep is good hygiene.
  - **Local `.env` (untracked):** contains `GEMINI_API_KEY=AQ.A****` and `GROQ_API_KEY=<empty>`.
- **Persistence/cache paths (`git check-ignore -v`):**
  - `data/ap_employee.db` -> ignored (`.gitignore:235:data/*.db`) — intended.
  - `backend/uploads/` -> ignored (`backend/.gitignore:2:uploads/`) — intended (83 local runtime files present locally, none tracked).
  - `data/cache/` -> ignored (`.gitignore:240:data/cache/`) — intended for local runs, **but impacts Render scanned PDF OCR if Tesseract is missing** (see Section 5).

---

## 5. BACKEND ON RENDER (READ-ONLY CHECK)

- **Start command & build setup:**
  - Configured in `Dockerfile` (no `render.yaml` or `Procfile`).
  - Base image: `FROM python:3.12-slim`.
  - System package: `apt-get update && apt-get install -y --no-install-recommends tesseract-ocr`.
  - Python deps: `pip install --no-cache-dir -r requirements.txt`.
  - Runtime command: `CMD uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}` — binds **`0.0.0.0`** and uses **`$PORT`**.
- **Python version:** `3.12` in `Dockerfile` (no `.python-version` or `runtime.txt` at root; note local `.venv` uses `3.14`).
- **Requirements completeness (`backend/` + `extraction/`):**
  - AST scan of all imports in `backend/` and `extraction/` found third-party packages: `PIL`, `dotenv`, `fastapi`, `google`, `groq`, `pydantic`, `pymupdf`, `pytesseract` (plus ASGI `uvicorn`, `python-multipart` for `UploadFile`, `httpx` for `TestClient`, `pytest` for tests).
  - **0 missing packages** in root `requirements.txt`.
- **Tesseract OCR & `data/cache/`:**
  - `Dockerfile:3` installs `tesseract-ocr`. Therefore, **if Render uses Runtime = Docker**, OCR works for scanned PDFs (`invoice_0024`–`0027`).
  - **Risk:** If Render was accidentally created with **Runtime = Python 3** (Native environment) instead of **Docker**, `tesseract` will **not** be installed, AND because `data/cache/` is `.gitignore`d (not committed), `invoice_0024`–`0027` will return empty OCR text and fail/flag on Render!
- **Persistence on Render Free Tier:**
  - `backend/main.py:40-48` (`lifespan`) calls `init_db()` and `seed_if_empty()`, which automatically re-creates schema and seeds `10` vendors, `40` POs, `45` PO lines, and `45` receipts whenever the DB is empty.
  - Uploaded PDFs go to `UPLOAD_DIR` (`backend/main.py:71,158`), which creates the directory on demand via `UPLOAD_DIR.mkdir(parents=True, exist_ok=True)`.
  - **Data-loss gap:** `Dockerfile:13-14` defaults to `/tmp/ap_employee.db` and `/tmp/uploads`. On Render **free tier** (no Persistent Disk available on free tier), every idle sleep/redeploy wipes `/tmp` (and any local container disk), erasing all uploaded invoices, reviews, and audit logs while re-seeding only the 10 vendors/40 POs/45 receipts. Even with a paid Persistent Disk (`/var/data`), `README.md:204-205` notes `DATABASE_PATH` and `UPLOAD_DIR` must be set manually in Render Env Vars.
- **CORS & Auth / Security:**
  - **CORS:** `CORSMiddleware` is **not configured** in `backend/main.py`. Streamlit server-side `requests` calls still succeed without CORS, while browser-based JS callers / external Swagger-like browser origins are blocked.
  - **Authentication:** **Zero authentication** on all endpoints (`POST /invoices/upload`, `POST /invoices/{id}/process`, `POST /invoices/{id}/review`, `POST /invoices/{id}/send-email`). Any internet client with the Render URL can upload files, consume LLM quota, and record approvals.
  - **Public reset endpoint:** None exposed (compliant with `docs/API_CONTRACTS.md` §11).
- **Hardcoded LLM model ID (`extraction/llm.py:29`):**
  - `GEMINI_MODEL = "gemini-3.5-flash-lite"` is hardcoded and cannot be overridden via env var without a code change. If Gemini rejects that model name at runtime, extraction and summaries will fail with `LLMError` unless switched to `LLM_PROVIDER=groq` + `GROQ_API_KEY`.
- **Live Render GET checks:** Skipped (`RENDER_BACKEND_URL` not provided / `NONE`).

---

## 6. UI ON STREAMLIT CLOUD (READ-ONLY CHECK)

- **Entry & page files:** `ui/app.py` registering `pages/1_Upload.py`, `pages/2_Review_Queue.py`, `pages/3_Dashboard.py`, `pages/4_Audit_Trail.py`.
- **Relative imports & file paths when run from repo root (`streamlit run ui/app.py`):**
  - Imports (`api_client`, `theme`, `labels`, `mock_api`): **Pass** — Streamlit places the entrypoint's directory (`ui/`) on `sys.path[0]`.
  - Asset paths (`ui/pages/1_Upload.py:20-22`, `ui/pages/3_Dashboard.py:22-23`): use `Path(__file__).resolve().parent.parent` (`UI_DIR`), resolving `ui/assets/hero_invoice.svg` and `ui/assets/shield_check.svg` accurately regardless of CWD.
  - Demo PDFs path (`ui/pages/1_Upload.py:22`): `UI_DIR.parent / "data" / "invoices"`. Confirmed **`40` PDF files (`invoice_0001.pdf`..`invoice_0040.pdf`) are tracked on `main`** (`git ls-files data/invoices | wc -l` = `40`).
  - **Broken config path on Streamlit Cloud:** Theme configuration is at `ui/.streamlit/config.toml`, **not** root `.streamlit/config.toml`. When Streamlit Community Cloud runs `ui/app.py` from repo root without `STREAMLIT_CONFIG_DIR=ui/.streamlit`, `.streamlit/config.toml` is **ignored** (reverts to Streamlit default theme and full hamburger/deploy toolbar instead of `#F4F2EA` cream canvas / `toolbarMode = "minimal"`).
- **Dependencies (`ui/requirements.txt` vs root `requirements.txt`):**
  - `ui/requirements.txt` contains: `streamlit`, `requests`, `pandas`, `python-dotenv` (no heavy backend packages).
  - **Missing direct dependency:** `ui/pages/3_Dashboard.py:11` directly imports `altair`, which is **not** listed in `ui/requirements.txt` (works today only transitively via `streamlit`, which risks breakage on future Streamlit versions or minimal envs).
  - **Build risk:** If Streamlit Cloud uses root `requirements.txt` instead of `ui/requirements.txt`, it unnecessarily builds `pymupdf`, `pytesseract`, `fastapi`, `google-genai`, `groq`, `reportlab`, and `faker` for the UI container.
- **Timeout mismatch (`ui/api_client.py:25`):**
  - `REQUEST_TIMEOUT = 15` (15 seconds). Render free tier cold starts (30–60s) and `POST /invoices/{id}/process` (PDF + OCR + up to 3 sequential 30s-timeout LLM calls) routinely exceed 15 seconds, causing `TIMEOUT` (`504`) errors in the UI.
- **Streamlit version vs features used:**
  - Uses `st.navigation`, `st.Page(..., icon=":material/...")`, `st.segmented_control`, `st.container(key=...)`, `width="stretch"`. Does not call `st.html`. Requires modern Streamlit (`>=1.40+`; local `.venv` uses `1.68.0`); `ui/requirements.txt` leaves `streamlit` unpinned (installs latest compatible version).
- **Live Streamlit Cloud check:** Skipped (`STREAMLIT_CLOUD_URL` not provided / `NONE`).

---

## 7. CONTRACT CHECK (UI <-> BACKEND)

### Backend Routes (`backend/main.py`) vs `docs/API_CONTRACTS.md`
| Method & Path | In `backend/main.py`? | In `docs/API_CONTRACTS.md`? | Shape / Behavior Notes |
|---|---|---|---|
| `GET /health` | Yes (`:83`) | Yes (§2) | Matches `{status, database, vendors_loaded}`. |
| `POST /invoices/upload` | Yes (`:108`) | Yes (§3) | Matches multipart `file`, returns `201` `{invoice_id, file_name, status, message}`. |
| `POST /invoices/{invoice_id}/process` | Yes (`:281`) | Yes (§4) | Returns `decision`, `status`, `reasons`, `rule_results`, `required_approver`, `payment_schedule`, plus `summary_text`, `email_draft` (added beyond §4 doc example). |
| `GET /invoices` | Yes (`:320`) | Yes (§5) | Matches paginated `{items, page, page_size, total_items, total_pages}`. |
| `GET /invoices/{invoice_id}` | Yes (`:361`) | Yes (§6) | Returns `extraction`, `decision`, `review`, plus `summary_text`, `email_draft` (beyond §6 doc example). |
| `POST /invoices/{invoice_id}/review` | Yes (`:456`) | Yes (§7) | **Doc drift:** Code returns `status: "PAID_SCHEDULED"` on `APPROVE` (`main.py:450`), matching §4 line 107, while §7 line 205/214 still illustrates `"PROCESSED"`. |
| `GET /audit/{invoice_id}` | Yes (`:419`) | Yes (§9) | Matches `{invoice_id, events: [{audit_id, event_type, actor, details, created_at}]}`. |
| `GET /stats` | Yes (`:538`) | Yes (§8) | Matches `{total_invoices, by_decision, by_status, total_invoice_value, flagged_invoice_value, money_protected: null}`. |
| `POST /invoices/{invoice_id}/send-email` | Yes (`:584`) | Yes (§10) | Matches `{invoice_id, email_status, email_type, recipient, subject, body}`. |

### `ui/api_client.py` Calls & UI Field Expectations vs Backend Response
| UI Call | Endpoint | Request Fields | Fields Read by UI | Backend Compatibility / Missing Fields |
|---|---|---|---|---|
| `api_client.health()` | `GET /health` | None | (None in current pages; used in diagnostics) | OK |
| `api_client.upload()` | `POST /invoices/upload` | `files={"file": (name, bytes, "application/pdf")}` | `invoice_id` | OK |
| `api_client.process()` | `POST /invoices/{id}/process` | None | `invoice_id`, `decision`, `status`, `reasons`, `required_approver`, `payment_schedule` (`invoice_due_date`, `recommended_pay_date`, `warnings`) | OK (returns all of these) |
| `api_client.list()` | `GET /invoices` | `page`, `page_size`, `status`, `decision` | `items[]` (`invoice_id`, `vendor_name`, `invoice_number`, `total`, `decision`, `status`), `total_items`, `total_pages`; `Review Queue` also checks optional `reasons`/`reason` | OK (`2_Review_Queue` falls back to `GET /invoices/{id}` when `reasons` absent) |
| `api_client.get()` | `GET /invoices/{id}` | None | `invoice_id`, `status`, `extraction` (`vendor_name`, `vendor_gstin`, `invoice_number`, `invoice_date`, `due_date`, `po_number`, `line_items`, `subtotal`, `tax_amount`, `total`, `bank_account_last4`, `grounding`, `evidence`, `extraction_warnings`), `decision`, `review`, **`summary_text`/`case_summary`**, **`email_draft`/`vendor_email_draft`**, **`matched_vendor`**, **`matched_po`**, **`matched_receipts`** | **Backend never returns** `matched_vendor`, `matched_po`, `matched_receipts`, `case_summary`, `vendor_email_draft` (UI checks safely with `.get()` -> stays hidden). `summary_text` and `email_draft` **are** returned by backend (`main.py:414-415`), though `mock_api.py` omits them. |
| `api_client.review()` | `POST /invoices/{id}/review` | JSON `{reviewer, outcome, comment}` | `outcome`, `status` | OK; **UI tab filter bug:** `2_Review_Queue.py:598` filters `Approved` as `decision == "FLAG" and status in ("PROCESSED", "PAID_SCHEDULED")`. High-value `AUTO_APPROVE` invoices (`> ₹50,000`) routed to `NEEDS_REVIEW` (`7f418bf`) disappear from both `Pending` and `Approved` tabs after approval. |
| `api_client.stats()` | `GET /stats` | None | `total_invoices`, `by_decision`, `total_invoice_value`, `flagged_invoice_value` (`money_protected` ignored) | OK |
| `api_client.audit()` | `GET /audit/{id}` | None | `events[]` (`audit_id`, `event_type`, `actor`, `details`, `created_at`) | **Event-name mismatch:** `4_Audit_Trail.py` handles mock `event_type`s (`invoice_processed`, `invoice_reviewed`), whereas real backend logs `invoice_decision_created`, `approval_routed`, `payment_schedule_recommended`, `payment_scheduled`, `summary_generated`, `review_recorded`. Against the real backend, Audit Trail falls back to generic `"Step recorded in the activity history."` with grey dots. |
| `api_client.send_email()` | `POST /invoices/{id}/send-email` | JSON `{"email_type": "CORRECTION_REQUEST"}` | `recipient`, `subject`, `body` | OK (`send_email` allows `CORRECTION_REQUEST` when `status == "NEEDS_REVIEW"`) |

### Status Values: Backend vs `ui/labels.py`
Backend `InvoiceStatus` (`UPLOADED`, `PROCESSING`, `PROCESSED`, `NEEDS_REVIEW`, `REJECTED`, `PAID_SCHEDULED`, `PROCESSING_FAILED`):
- Mapped in `ui/labels.py`: `NEEDS_REVIEW`, `PROCESSED`, `REJECTED`, `PAID_SCHEDULED`, `PROCESSING_FAILED`.
- **Unmapped in `ui/labels.py`** (fall back to raw uppercase enum): `UPLOADED`, `PROCESSING`.

### `ui/check_contract.py`
- `ui/check_contract.py` **does not exist**, and no local backend was running on `http://127.0.0.1:8000` (skipped per instructions).

---

## 8. N8N

- **`n8n/workflow.json` does not exist** anywhere in the repository or in any git branch (`git log --all --stat -- '*n8n*'` is empty).
- Consequently, Channel B (email intake -> n8n -> Render backend `/invoices/upload` -> `/process` -> notification) has **no implementation in version control** and cannot be audited for URLs, multipart `file` / `application/pdf` upload, `invoice_id` chaining, or embedded credentials.

---

## 9. END-TO-END PATH TABLE

### Channel A: Browser -> Streamlit Cloud -> Render Backend -> SQLite -> Extraction/LLM -> UI
| Hop | Status | Reason |
|---|---|---|
| 1. Browser -> Streamlit Cloud (`ui/app.py`) | **PASS (with caveat)** | Entry file and page paths work from repo root, but `ui/.streamlit/config.toml` is ignored on Streamlit Cloud (falls back to default Streamlit theme/chrome). |
| 2. Streamlit Cloud Secrets -> `ui/api_client.py` | **FAIL-RISK** | Works **only** if `API_URL="https://..."` and `USE_MOCK="False"` (quoted string!). Unquoted `USE_MOCK = false` silently drops back to `USE_MOCK="True"` (mock mode); missing `API_URL` falls back to `http://localhost:8000`. |
| 3. Streamlit Cloud -> Render `/invoices/upload` & `/process` | **FAIL-RISK** | `REQUEST_TIMEOUT = 15`s in `ui/api_client.py:25` is shorter than Render cold starts (30–60s) and `/process` OCR+LLM calls (up to 3×30s calls). |
| 4. Render Container -> SQLite (`backend/db.py`) | **FAIL (Free Tier)** | `Dockerfile` defaults to `/tmp/ap_employee.db` & `/tmp/uploads` which are wiped on Render free-tier spin-down/restart (re-seeds 10 vendors/40 POs only; uploaded invoices lost). |
| 5. Render Backend -> Tesseract OCR + LLM (`extraction/`) | **UNKNOWN / RISK** | Docker installs `tesseract-ocr` (`PASS` if Docker runtime); `extraction/llm.py:29` hardcodes `GEMINI_MODEL = "gemini-3.5-flash-lite"` which cannot be overridden by env var if invalid for account/API. |
| 6. Render Response -> UI (`Review Queue`, `Audit Trail`) | **FAIL (partial)** | `4_Audit_Trail.py` expects mock event names (`invoice_processed`, `invoice_reviewed`) instead of backend names (`invoice_decision_created`, `review_recorded`); `2_Review_Queue.py` hides approved `> ₹50k` `AUTO_APPROVE` invoices. |

### Channel B: Email -> n8n -> Render Backend `/invoices/upload` -> `/process` -> Notify
| Hop | Status | Reason |
|---|---|---|
| 1. IMAP Email Trigger -> n8n Workflow | **FAIL** | `n8n/workflow.json` is completely missing from the repository on all branches. |
| 2. n8n -> Render `/invoices/upload` -> `/process` | **FAIL** | No workflow definition exists; unverified multipart field `file` (`application/pdf`), `invoice_id` extraction, and hosted Render URL wiring. |
| 3. n8n -> Notification | **FAIL** | Not present in repo. |

### Channel C: Local Dev (`Streamlit 8501 -> Uvicorn 8000`)
| Hop | Status | Reason |
|---|---|---|
| 1. Local Uvicorn (`127.0.0.1:8000`) -> SQLite (`data/ap_employee.db`) | **PASS** | `init_db()` + `seed_if_empty()` initializes and seeds DB automatically; `pytest --collect-only` collects 153 tests cleanly. |
| 2. Local Streamlit (`ui/app.py`) -> Uvicorn (`127.0.0.1:8000`) | **PASS** | Local `.env` sets `API_URL=http://127.0.0.1:8000` and `USE_MOCK=False` (`STREAMLIT_CONFIG_DIR=ui/.streamlit` needed locally for theme). |
| 3. Local `/process` LLM extraction & Audit Trail UI | **PASS / PARTIAL** | `4_Audit_Trail.py` shows fallback grey cards for real backend `invoice_decision_created` / `review_recorded` events; Gemini calls depend on valid `GEMINI_API_KEY` and `gemini-3.5-flash-lite` availability. |

---

## 10. ISSUE LIST

| # | Severity | What is Wrong | Exact `file:line` or Setting | Owner | Smallest Fix (1 sentence) |
|---:|---|---|---|---|---|
| 1 | **CRITICAL** | Missing `n8n/workflow.json`: no n8n workflow exists anywhere in the repo on any branch. | `n8n/workflow.json` (missing) | **D** | Export and commit the n8n workflow JSON using the hosted Render backend URL and multipart `file` (`application/pdf`) upload followed by `/process`. |
| 2 | **CRITICAL** | Render free tier wipes SQLite DB and uploaded PDFs on sleep/redeploy (`/tmp` defaults and no persistent disk on free tier). | `Dockerfile:13-14`, `backend/db.py:22-25` | **C** | Attach a Render Persistent Disk at `/var/data` (`DATABASE_PATH=/var/data/ap_employee.db`, `UPLOAD_DIR=/var/data/uploads`) or move persistence to an external managed Postgres/storage service. |
| 3 | **CRITICAL** | Zero authentication on mutating backend endpoints (`upload`, `process`, `review`, `send-email`) publicly exposes LLM quota and approvals. | `backend/main.py:108,281,456,584` | **C** | Require an API key / bearer token header (`X-API-Key`) on backend endpoints and pass it from Streamlit Cloud Secrets and n8n. |
| 4 | **HIGH** | Streamlit Secrets trap: `ui/api_client.py` reads only `os.getenv` and defaults `USE_MOCK` to `"True"`; unquoted TOML `USE_MOCK = false` or `[section]` blocks silently keep the hosted UI in Mock Mode or point to `localhost:8000`. | `ui/api_client.py:27,32,38` | **D** | Read `st.secrets` as a fallback before `os.getenv` in `ui/api_client.py` (or enforce quoted string `USE_MOCK = "False"` and top-level `API_URL` in Streamlit Secrets). |
| 5 | **HIGH** | UI HTTP timeout of 15s will time out on Render cold starts (30–60s) and `/process` OCR + 3×30s LLM calls. | `ui/api_client.py:25` (`REQUEST_TIMEOUT = 15`) | **D** | Increase `REQUEST_TIMEOUT` (e.g. `60`–`90` seconds, or separate longer timeout for `process()`) so cold starts and `/process` do not fail. |
| 6 | **HIGH** | Hardcoded Gemini model string `"gemini-3.5-flash-lite"` cannot be changed via env var if the API rejects that model name. | `extraction/llm.py:29` (`GEMINI_MODEL`) | **B** | Read `GEMINI_MODEL` from `os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")` (or confirmed working model ID) so model selection is configurable without redeploying code. |
| 7 | **HIGH** | Audit Trail UI handles mock event names (`invoice_processed`, `invoice_reviewed`) instead of real backend event names (`invoice_decision_created`, `review_recorded`, `payment_scheduled`). | `ui/pages/4_Audit_Trail.py:206-256` vs `backend/services/processor.py:217` & `backend/main.py:494` | **D / C** | Map real backend `event_type` values (`invoice_decision_created`, `review_recorded`, `payment_scheduled`, `summary_generated`) in `ui/pages/4_Audit_Trail.py`. |
| 8 | **MEDIUM** | Streamlit Cloud ignores `ui/.streamlit/config.toml` because its CWD is the repo root, dropping the custom theme and minimal toolbar. | `ui/.streamlit/config.toml` (missing `.streamlit/config.toml` at root) | **D** | Copy or move `ui/.streamlit/config.toml` to `.streamlit/config.toml` at the repository root. |
| 9 | **MEDIUM** | Review Queue `Approved` & `All` tabs filter strictly on `decision == "FLAG"`, hiding `> ₹50,000` `AUTO_APPROVE` invoices once approved from `NEEDS_REVIEW` to `PAID_SCHEDULED`. | `ui/pages/2_Review_Queue.py:594-599` vs `backend/services/processor.py:149-155` | **D** | Include `PAID_SCHEDULED` (and any reviewed) invoices in `Approved`/`All` tab filters regardless of initial `decision`. |
| 10 | **MEDIUM** | `altair` is imported directly in the UI without being explicitly listed in `ui/requirements.txt`. | `ui/pages/3_Dashboard.py:11`, `ui/requirements.txt` | **D** | Add `altair` explicitly to `ui/requirements.txt` and ensure Streamlit Cloud installs `ui/requirements.txt` rather than heavy root `requirements.txt`. |
| 11 | **MEDIUM** | Contract doc drift & unmapped statuses: `docs/API_CONTRACTS.md` §7 still says `APPROVE -> PROCESSED` instead of `PAID_SCHEDULED`, and `ui/labels.py` lacks friendly labels for `UPLOADED` and `PROCESSING`. | `docs/API_CONTRACTS.md:205,214`, `ui/labels.py:7-26` | **C / D** | Update `docs/API_CONTRACTS.md` §7 to `PAID_SCHEDULED` and add `UPLOADED` / `PROCESSING` entries to `ui/labels.py`. |
| 12 | **LOW** | Stale unmerged branch `origin/c-backend` and stray root file `baton-passperson c to a` create branch/doc confusion; `CORS` is absent if browser JS clients are ever added. | `origin/c-backend`, `baton-passperson c to a`, `backend/main.py:50` | **C / D** | Archive/delete obsolete `origin/c-backend`, move/remove `baton-passperson c to a`, and add `CORSMiddleware` only if browser-direct calls are introduced. |

---

## 11. WHAT I CANNOT SEE

The following items live outside the repository and could **not** be verified:

1. **Hosted URLs (`RENDER_BACKEND_URL`, `STREAMLIT_CLOUD_URL`, `N8N_URL`)**  
   - *Why unseen:* Not supplied in inputs and not stored in the repository.  
   - *How to check:* Paste the live URLs and run:
     ```bash
     curl -i https://<your-render-service>.onrender.com/health
     curl -i https://<your-render-service>.onrender.com/stats
     curl -I https://<your-streamlit-app>.streamlit.app
     ```
2. **Render Dashboard Settings, Env Vars & Deployed Commit**  
   - *How to check:* Render Dashboard → your Web Service →  
     - **Settings → Branch & Runtime**: verify Branch = `main`, Runtime = **Docker** (required for `tesseract-ocr`).  
     - **Events / Deploys**: verify latest deploy commit matches `7f418bf`.  
     - **Environment**: verify `GEMINI_API_KEY` (or `GROQ_API_KEY`), `LLM_PROVIDER`, and (if using Disk) `DATABASE_PATH=/var/data/ap_employee.db`, `UPLOAD_DIR=/var/data/uploads`.  
     - **Disks / Plan**: confirm whether you are on Free tier (ephemeral disk) or Starter+ with a `/var/data` disk.
3. **Streamlit Community Cloud App Config & Secrets**  
   - *How to check:* Streamlit Cloud (`share.streamlit.io`) → App **Manage app** → **⋮ Settings**:  
     - **General**: confirm Repository, Branch = `main`, Main file path = `ui/app.py`, Python version.  
     - **Secrets**: confirm top-level **quoted** keys:  
       ```toml
       API_URL = "https://<your-render-service>.onrender.com"
       USE_MOCK = "False"
       ```
4. **n8n Instance Workflows, Credentials & Webhook/HTTP Nodes**  
   - *How to check:* Open your n8n workspace → **Workflows** → open the AP invoice workflow → verify IMAP credentials, HTTP Request node URLs (must point to `https://<your-render-service>.onrender.com/invoices/upload` and `.../process`, never `localhost` or an expired `ngrok` URL), multipart field name `file`, and download **Workflow → Download** to `n8n/workflow.json`.
5. **Live Gemini / Groq API Key Validity & Quota**  
   - *Why unseen:* Read-only audit did not send live API requests to Gemini/Groq.  
   - *How to check:* Verify key quota in Google AI Studio / Groq Console and test uploading one PDF (`invoice_0001.pdf` and scanned `invoice_0024.pdf`) after fixing `GEMINI_MODEL` / Secrets.

