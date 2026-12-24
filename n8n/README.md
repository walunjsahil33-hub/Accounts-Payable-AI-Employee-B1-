# n8n Email Intake Workflow

This folder contains the n8n workflow (`workflow.json`) that watches a test inbox for incoming PDF invoices, sends them to the FastAPI backend, and emails a reviewer when an invoice is flagged (`decision == "FLAG"`).

> **Important:** n8n contains **no business rules and no maths**. All validation, matching, and approval routing happen inside the FastAPI backend.

---

## Important Rule for Hosted n8n (n8n Cloud)

**n8n Cloud cannot reach `localhost` or `127.0.0.1`** (those point to n8n Cloud's own container, not your laptop).

- Use your hosted **Render backend URL** (for example `https://your-service.onrender.com`), **or**
- If you are temporarily testing against a backend running on your laptop, expose port `8000` with **`ngrok`**:
  ```bash
  ngrok http 8000
  ```
  and use the `https://....ngrok-free.app` URL.

---

## How the Workflow Works

1. **Gmail Trigger (New Email with Attachment):** Polls a dedicated test Gmail inbox for emails with attachments. *(If you prefer IMAP instead of Gmail OAuth, swap this trigger node for n8n's **Email Trigger (IMAP)** node with "Download Attachments" enabled.)*
2. **Prepare PDF Binary (Force `application/pdf`):** Finds the `.pdf` attachment and ensures its MIME type is set to `application/pdf` (many email servers tag PDFs as `application/octet-stream`, which the backend rejects with HTTP `415`).
3. **Upload Invoice PDF (`POST {API_URL}/invoices/upload`):** Sends `multipart/form-data` with binary field name **`file`** and `Content-Type: application/pdf`.
4. **Process Invoice (`POST {API_URL}/invoices/{invoice_id}/process`):** Reads `invoice_id` from the upload response and runs backend extraction + deterministic checks.
5. **Decision Equals FLAG? (`IF` node):** Checks `{{$json.decision}} === "FLAG"`.
6. **Gmail Notify Reviewer:** Sends a plain-English alert email containing `invoice_id`, `reasons`, `required_approver`, and a link to the Streamlit Review Queue.

---

## Beginner Setup Steps

### Step 1: Import the workflow
1. Open your n8n workspace (**n8n Cloud** or self-hosted n8n).
2. Click **Add workflow** → **⋮ (menu)** → **Import from File...**.
3. Select `n8n/workflow.json` from this repository.

### Step 2: Set your hosted URLs
Set these two values either in **n8n Variables** (`Settings → Variables`, recommended) or directly inside the node URLs / message if your plan does not include Variables:

| Variable | Value |
|---|---|
| `API_URL` | Your Render backend URL, e.g. `https://your-service.onrender.com` (no trailing slash) |
| `STREAMLIT_URL` | Your Streamlit Community Cloud URL, e.g. `https://your-app.streamlit.app` |

*(If your n8n plan does not support `$vars`, edit the **Upload Invoice PDF**, **Process Invoice**, and **Gmail Notify Reviewer** nodes directly and replace the `($vars.API_URL || '...')` / `($vars.STREAMLIT_URL || '...')` expression with your actual Render and Streamlit URLs.)*

### Step 3: Connect a dedicated test Gmail account
> Never connect a personal or work inbox for a demo. Create a dedicated test Gmail account.

1. Click **Gmail Trigger (New Email with Attachment)** → **Credential to connect with** → **Create New Credential** → **Sign in with Google** (test account).
2. Click **Gmail Notify Reviewer**, select the **same Gmail credential**, and change **To** (`YOUR_TEST_REVIEWER_EMAIL@example.invalid`) to your test reviewer email address.
3. Click **Save** in the top-right corner.

---

## How to Test with One Email

1. Make sure your Render backend is awake by visiting `https://<your-render-service>.onrender.com/health` in a browser (wait ~30–60s on free tier until it returns `{"status":"ok",...}`).
2. In n8n, toggle the workflow **Active** (or click **Test workflow** / **Execute step** on the trigger node).
3. From another email account, send one email to your dedicated test Gmail inbox:
   - **Subject:** `Test invoice`
   - **Attachment:** [`data/invoices/invoice_0029.pdf`](../data/invoices/invoice_0029.pdf) *(synthetic flagged invoice — Price above PO)*
4. Within 1 minute (or immediately when testing manually), inspect the execution log in n8n:
   - **Prepare PDF Binary** outputs binary property `pdf_file` with `mimeType: application/pdf`.
   - **Upload Invoice PDF** returns HTTP `201` with `invoice_id` (e.g. `INV-...`).
   - **Process Invoice** returns HTTP `200` with `"decision": "FLAG"`.
   - **Decision Equals FLAG?** routes to **true** and **Gmail Notify Reviewer** sends the alert containing the `invoice_id`, `reasons`, and Streamlit link.
5. Open your **Streamlit app** → **Review Queue** and confirm the uploaded invoice appears under **Pending**.

