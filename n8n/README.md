# n8n Email Intake Workflow

This folder contains the n8n workflow (`AP AI Employee - Email Invoice Intake`, in `n8n/workflow.json`) that watches a dedicated test Gmail inbox for incoming PDF invoices, sends them to the hosted FastAPI backend, and emails a reviewer when an invoice is flagged (`decision == "FLAG"`).

> **Important:** n8n contains **no business rules and no maths**. All validation, matching, and approval routing happen inside the FastAPI backend.

---

## Hosted URLs Used by This Workflow

- **Backend API (Render):** `https://accounts-payable-ai-employee-b1.onrender.com`
- **Review App (Streamlit):** `https://ap-ai-employee.streamlit.app/`

These URLs are already set directly inside the workflow nodes. **n8n Cloud cannot reach `localhost` or `127.0.0.1`**, so keep the Render backend URL when running on n8n Cloud. *(If you ever want to test temporarily against a backend running on your own computer, expose port `8000` with `ngrok http 8000` and replace the Render URL in **Upload Invoice PDF** and **Process Invoice** with your `https://...` ngrok URL.)*

---

## How the Workflow Works (Exact Nodes)

1. **Gmail Trigger (New Email with Attachment):** Polls your dedicated test Gmail inbox every minute for emails that have attachments (`has:attachment`) and downloads them.
2. **Prepare PDF Binary (Force application/pdf):** Finds the `.pdf` attachment and forces its binary field (`pdf_file`) to `mimeType: application/pdf` (many mail servers tag PDFs as `application/octet-stream`, which the backend rejects).
3. **Upload Invoice PDF:** Sends `POST https://accounts-payable-ai-employee-b1.onrender.com/invoices/upload` as `multipart/form-data` with binary field name `file` (mapped from `pdf_file`).
4. **Process Invoice:** Reads `invoice_id` from the upload response and sends `POST https://accounts-payable-ai-employee-b1.onrender.com/invoices/{{ encodeURIComponent($json.invoice_id) }}/process` to run extraction and validation checks.
5. **Decision Equals FLAG?:** Checks whether `{{ $json.decision }}` equals `FLAG`.
6. **Gmail Notify Reviewer:** If true, sends an alert email to `YOUR_REVIEWER_EMAIL@example.com` containing the `invoice_id`, `status`, `required_approver`, `reasons`, and a link to `https://ap-ai-employee.streamlit.app/`.

---

## Beginner Setup Steps

### Step 1: Import `n8n/workflow.json`
1. Open your n8n workspace (**n8n Cloud** or self-hosted n8n).
2. Click **Add workflow** → **⋮** (top-right menu) → **Import from File...**.
3. Choose `n8n/workflow.json` from this repository.

### Step 2: Connect Gmail with "Sign in with Google"
> Never connect a personal or work inbox for a demo. Use a dedicated test Gmail account.

1. Double-click **Gmail Trigger (New Email with Attachment)**.
2. Under **Credential to connect with**, click **Create New Credential**, choose **Sign in with Google**, and sign in with your dedicated test Gmail account. *(The exported JSON uses the placeholder ID `YOUR_GMAIL_CREDENTIAL_ID` — creating and selecting your credential here replaces it in your n8n workspace.)*
3. Double-click **Gmail Notify Reviewer**.
4. Under **Credential to connect with**, select the **same Gmail credential** you just connected.
5. In the **To** field, replace `YOUR_REVIEWER_EMAIL@example.com` with **your own email address** where you want flagged-invoice alerts delivered.
6. Click **Save** in the top-right corner of n8n.

---

## How to Test with One Email

1. Wake up the free Render backend first by opening `https://accounts-payable-ai-employee-b1.onrender.com/health` in your browser (it may take ~30–60 seconds on a cold start until it returns `{"status":"ok",...}`).
2. In n8n, toggle the workflow **Active** (or click **Execute step** / test the workflow manually).
3. From another email address, send one email to your connected test Gmail inbox:
   - **Subject:** `Test invoice`
   - **Attachment:** [`data/invoices/invoice_0029.pdf`](../data/invoices/invoice_0029.pdf) *(a synthetic flagged invoice — Price above PO)*
4. Check the execution in n8n:
   - **Prepare PDF Binary (Force application/pdf)** outputs `pdf_file` as `application/pdf`.
   - **Upload Invoice PDF** returns `invoice_id`.
   - **Process Invoice** returns `"decision": "FLAG"`.
   - **Decision Equals FLAG?** takes the **true** branch and **Gmail Notify Reviewer** sends the email to the address you put in **To**.
5. Open `https://ap-ai-employee.streamlit.app/`, go to **Review Queue**, and confirm the invoice appears under **Pending**.
