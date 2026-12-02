
import os
import json
import uuid

from pathlib import Path
from datetime import datetime, timezone

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse

from backend.db import get_db, BASE_DIR


app = FastAPI(
    title="Accounts Payable AI Employee",
    description="AI-assisted invoice processing backend",
    version="1.0.0"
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

UPLOAD_DIR = BASE_DIR / "data" / "uploads"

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
