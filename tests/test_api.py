"""FastAPI endpoint integration tests using an isolated temporary SQLite database."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import db as backend_db
from backend import main as backend_main
from backend.services.extraction_adapter import ExtractionUnavailable

INVOICES_DIR = Path(__file__).resolve().parent.parent / "data" / "invoices"
TRUTH_DIR = Path(__file__).resolve().parent.parent / "data" / "truth"


def _truth_payload(name: str) -> dict:
    return json.loads((TRUTH_DIR / name).read_text(encoding="utf-8"))


def _upload_sample(client: TestClient, pdf_name: str = "invoice_0001.pdf", upload_as: str | None = None) -> str:
    pdf_bytes = (INVOICES_DIR / pdf_name).read_bytes()
    resp = client.post(
        "/invoices/upload",
        files={"file": (upload_as or pdf_name, pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201
    return resp.json()["invoice_id"]


def test_health_endpoint_reports_seeded_vendors(api_client: TestClient) -> None:
    resp = api_client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "database": "connected",
        "vendors_loaded": 10,
    }


def test_upload_valid_pdf_and_error_cases(
    api_client: TestClient,
    isolated_backend_env: dict[str, Path],
    monkeypatch,
) -> None:
    pdf_bytes = (INVOICES_DIR / "invoice_0001.pdf").read_bytes()
    valid = api_client.post(
        "/invoices/upload",
        files={"file": ("../../evil_name.pdf", pdf_bytes, "application/pdf")},
    )
    assert valid.status_code == 201
    body = valid.json()
    assert body["invoice_id"].startswith("INV-")
    assert body["file_name"] == "evil_name.pdf"
    assert body["status"] == "UPLOADED"
    saved_files = list(isolated_backend_env["upload_dir"].glob("*.pdf"))
    assert len(saved_files) == 1
    assert saved_files[0].name == f"{body['invoice_id']}.pdf"

    wrong_type = api_client.post(
        "/invoices/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert wrong_type.status_code == 415
    assert wrong_type.json()["code"] == "UNSUPPORTED_MEDIA_TYPE"

    empty_file = api_client.post(
        "/invoices/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_file.status_code == 400
    assert empty_file.json()["code"] == "EMPTY_FILE"

    fake_pdf = api_client.post(
        "/invoices/upload",
        files={"file": ("fake.pdf", b"not-a-pdf-header", "application/pdf")},
    )
    assert fake_pdf.status_code == 415
    assert fake_pdf.json()["code"] == "INVALID_PDF"

    monkeypatch.setattr(backend_main, "MAX_UPLOAD_SIZE", 10)
    too_large = api_client.post(
        "/invoices/upload",
        files={"file": ("big.pdf", pdf_bytes, "application/pdf")},
    )
    assert too_large.status_code == 413
    assert too_large.json()["code"] == "FILE_TOO_LARGE"


def test_process_list_detail_stats_and_audit_flow(api_client: TestClient) -> None:
    inv_ok = _upload_sample(api_client, "invoice_0001.pdf")
    inv_flag = _upload_sample(api_client, "invoice_0029.pdf")

    p1_payload = {**_truth_payload("invoice_0001.json"), "invoice_id": inv_ok}
    p2_payload = {**_truth_payload("invoice_0029.json"), "invoice_id": inv_flag}

    with patch("backend.main.extract_for_invoice", side_effect=[p1_payload, p2_payload]):
        res1 = api_client.post(f"/invoices/{inv_ok}/process")
        res2 = api_client.post(f"/invoices/{inv_flag}/process")

    assert res1.status_code == 200
    assert res1.json()["decision"] == "AUTO_APPROVE"
    assert res1.json()["status"] == "PROCESSED"

    assert res2.status_code == 200
    assert res2.json()["decision"] == "FLAG"
    assert res2.json()["status"] == "NEEDS_REVIEW"

    listed_all = api_client.get("/invoices?page=1&page_size=10")
    assert listed_all.status_code == 200
    assert listed_all.json()["total_items"] == 2

    listed_flagged = api_client.get("/invoices?status=NEEDS_REVIEW&decision=FLAG")
    assert listed_flagged.status_code == 200
    assert [i["invoice_id"] for i in listed_flagged.json()["items"]] == [inv_flag]

    bad_page = api_client.get("/invoices?page=0")
    assert bad_page.status_code == 422
    assert bad_page.json()["code"] == "VALIDATION_ERROR"

    detail = api_client.get(f"/invoices/{inv_ok}")
    assert detail.status_code == 200
    assert detail.json()["extraction"]["invoice_number"] == p1_payload["invoice_number"]
    assert detail.json()["decision"]["decision"] == "AUTO_APPROVE"

    stats = api_client.get("/stats")
    assert stats.status_code == 200
    stats_body = stats.json()
    assert stats_body["total_invoices"] == 2
    assert stats_body["by_decision"] == {"AUTO_APPROVE": 1, "FLAG": 1, "REJECT": 0}
    expected_flag_total = str(Decimal(str(p2_payload["total"])).quantize(Decimal("0.01")))
    assert stats_body["money_protected"] == expected_flag_total

    audit = api_client.get(f"/audit/{inv_flag}")
    assert audit.status_code == 200
    events = [e["event_type"] for e in audit.json()["events"]]
    assert events[0] == "invoice_uploaded"
    assert "invoice_decision_created" in events


def test_extraction_failure_and_already_processing_errors(api_client: TestClient) -> None:
    inv_id = _upload_sample(api_client, "invoice_0001.pdf")

    with patch(
        "backend.main.extract_for_invoice",
        side_effect=ExtractionUnavailable("LLM offline"),
    ):
        failed = api_client.post(f"/invoices/{inv_id}/process")

    assert failed.status_code == 503
    assert failed.json()["code"] == "EXTRACTION_FAILED"

    detail = api_client.get(f"/invoices/{inv_id}")
    assert detail.json()["status"] == "PROCESSING_FAILED"

    with backend_db.get_db() as conn:
        conn.execute(
            "UPDATE invoices SET status = 'PROCESSING' WHERE invoice_id = ?",
            (inv_id,),
        )
    conflict = api_client.post(f"/invoices/{inv_id}/process")
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "ALREADY_PROCESSING"


def test_review_workflow_transitions_audit_and_emails(api_client: TestClient) -> None:
    inv_id = _upload_sample(api_client, "invoice_0029.pdf")
    payload = {**_truth_payload("invoice_0029.json"), "invoice_id": inv_id}
    with patch("backend.main.extract_for_invoice", return_value=payload):
        proc = api_client.post(f"/invoices/{inv_id}/process")
    assert proc.status_code == 200

    blank_rev = api_client.post(
        f"/invoices/{inv_id}/review",
        json={"reviewer": "   ", "outcome": "APPROVE"},
    )
    assert blank_rev.status_code == 422
    assert blank_rev.json()["code"] == "VALIDATION_ERROR"

    corr = api_client.post(
        f"/invoices/{inv_id}/review",
        json={"reviewer": "A. Rao", "outcome": "REQUEST_CORRECTION", "comment": "Need PO clarification"},
    )
    assert corr.status_code == 201
    assert corr.json()["status"] == "NEEDS_REVIEW"

    corr_mail = api_client.post(
        f"/invoices/{inv_id}/send-email",
        json={"email_type": "CORRECTION_REQUEST"},
    )
    assert corr_mail.status_code == 200
    assert corr_mail.json()["email_status"] == "SIMULATED"

    approved = api_client.post(
        f"/invoices/{inv_id}/review",
        json={"reviewer": "S. Mehta", "outcome": "APPROVE", "comment": "Verified with vendor"},
    )
    assert approved.status_code == 201
    assert approved.json()["status"] == "PAID_SCHEDULED"

    second_review = api_client.post(
        f"/invoices/{inv_id}/review",
        json={"reviewer": "S. Mehta", "outcome": "REJECT"},
    )
    assert second_review.status_code == 409
    assert second_review.json()["code"] == "INVALID_STATE"

    detail = api_client.get(f"/invoices/{inv_id}").json()
    assert detail["decision"]["decision"] == "FLAG"  # original automated decision preserved
    assert detail["review"]["outcome"] == "APPROVE"

    bad_mail = api_client.post(
        f"/invoices/{inv_id}/send-email",
        json={"email_type": "CORRECTION_REQUEST"},
    )
    assert bad_mail.status_code == 409

    ok_mail = api_client.post(
        f"/invoices/{inv_id}/send-email",
        json={"email_type": "APPROVAL_NOTIFICATION"},
    )
    assert ok_mail.status_code == 200

    audit_events = api_client.get(f"/audit/{inv_id}").json()["events"]
    actors = [e["actor"] for e in audit_events]
    assert "human:A. Rao" in actors
    assert "human:S. Mehta" in actors
    assert any(e["event_type"] == "email_sent_simulated" for e in audit_events)


def test_review_reject_and_missing_invoice_404s(api_client: TestClient) -> None:
    assert api_client.get("/invoices/INV-MISSING").status_code == 404
    assert api_client.get("/audit/INV-MISSING").status_code == 404
    assert (
        api_client.post(
            "/invoices/INV-MISSING/review",
            json={"reviewer": "Reviewer", "outcome": "REJECT"},
        ).status_code
        == 404
    )
    assert (
        api_client.post(
            "/invoices/INV-MISSING/send-email",
            json={"email_type": "APPROVAL_NOTIFICATION"},
        ).status_code
        == 404
    )

    inv_id = _upload_sample(api_client, "invoice_0029.pdf")
    payload = {**_truth_payload("invoice_0029.json"), "invoice_id": inv_id}
    with patch("backend.main.extract_for_invoice", return_value=payload):
        api_client.post(f"/invoices/{inv_id}/process")

    rej = api_client.post(
        f"/invoices/{inv_id}/review",
        json={"reviewer": "Finance Lead", "outcome": "REJECT", "comment": "Unresolved variance"},
    )
    assert rej.status_code == 201
    assert rej.json()["status"] == "REJECTED"
