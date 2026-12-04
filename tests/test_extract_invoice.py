"""Unit tests for extraction.reader.extract_invoice (offline, mocked LLM)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
from typing import Any
from unittest.mock import patch

import pytest

from extraction.llm import LLMError
from extraction import reader

INVOICES_DIR = Path("data/invoices")
TRUTH_DIR = Path("data/truth")

_LLM_KEYS = (
    "vendor_name",
    "vendor_gstin",
    "invoice_number",
    "invoice_date",
    "due_date",
    "po_number",
    "line_items",
    "subtotal",
    "tax_amount",
    "total",
    "bank_account_last4",
    "currency",
)


def _truth_to_llm_dict(invoice_filename: str) -> dict[str, Any]:
    """Build the 12-field LLM response dict from a truth JSON file."""
    truth_name = Path(invoice_filename).with_suffix(".json").name
    truth = json.loads((TRUTH_DIR / truth_name).read_text(encoding="utf-8"))
    return {key: truth[key] for key in _LLM_KEYS}


def _truth_to_llm_json(invoice_filename: str) -> str:
    """Return a JSON string representing the 12 LLM fields for an invoice."""
    return json.dumps(_truth_to_llm_dict(invoice_filename))


@pytest.fixture(autouse=True)
def _isolated_cache_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Ensure tests never read or write the real data/cache directory."""
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr(reader, "CACHE_DIR", cache_dir)
    return cache_dir


def test_extract_invoice_digital_happy_path() -> None:
    """Verify digital extraction, grounding, evidence, and derived IDs on invoice_0001."""
    llm_json = _truth_to_llm_json("invoice_0001.pdf")
    with patch("extraction.reader.ask_llm", return_value=llm_json) as mock_llm:
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0001.pdf"))

    assert mock_llm.call_count == 1
    assert result["invoice_id"] == "INV-DEMO-0001"
    assert result["file_name"] == "invoice_0001.pdf"
    assert result["vendor_name"] == "Kaveri Industrial Components Pvt Ltd"
    assert result["total"] == "18880.00"
    assert result["field_confidence"] == {
        "invoice_number": 1.0,
        "vendor_gstin": 1.0,
        "po_number": 1.0,
        "total": 1.0,
    }
    assert result["grounding"] == {
        "invoice_number": True,
        "vendor_gstin": True,
        "po_number": True,
        "total": True,
    }
    assert result["evidence"]["invoice_number"] is not None
    assert result["extraction_warnings"] == []


@pytest.mark.skipif(
    shutil.which("tesseract") is None or reader.pytesseract is None,
    reason="Tesseract OCR binary or pytesseract is not installed.",
)
def test_extract_invoice_scanned_0024_with_mocked_llm() -> None:
    """Verify OCR path works end-to-end on scanned invoice_0024.pdf with mocked LLM."""
    llm_json = _truth_to_llm_json("invoice_0024.pdf")
    with patch("extraction.reader.ask_llm", return_value=llm_json) as mock_llm:
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0024.pdf"))

    assert mock_llm.call_count == 1
    assert result["invoice_id"] == "INV-DEMO-0024"
    assert result["total"] == "70000.00"
    assert result["field_confidence"] == {
        "invoice_number": 1.0,
        "vendor_gstin": 1.0,
        "po_number": 1.0,
        "total": 1.0,
    }
    assert all(result["grounding"].values())


def test_extract_invoice_strips_markdown_code_fences() -> None:
    """Verify ```json fences around LLM output are stripped before parsing."""
    fenced = f"```json\n{_truth_to_llm_json('invoice_0001.pdf')}\n```"
    with patch("extraction.reader.ask_llm", return_value=fenced):
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0001.pdf"))

    assert result["invoice_number"] == "KIC/2026/1001"
    assert result["extraction_warnings"] == []


def test_extract_invoice_retries_once_on_malformed_json() -> None:
    """Verify malformed JSON triggers one retry with the error appended."""
    valid = _truth_to_llm_json("invoice_0001.pdf")
    with patch("extraction.reader.ask_llm", side_effect=["{bad json", valid]) as mock_llm:
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0001.pdf"))

    assert mock_llm.call_count == 2
    assert "previous response was invalid" in mock_llm.call_args_list[1].args[0].lower()
    assert result["invoice_number"] == "KIC/2026/1001"


def test_extract_invoice_malformed_twice_returns_failure_payload() -> None:
    """Verify two invalid LLM JSON responses return a contract-valid failure payload."""
    with patch("extraction.reader.ask_llm", side_effect=["not json", "still bad"]):
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0001.pdf"))

    assert result["invoice_number"] is None
    assert result["line_items"] == []
    assert all(score == 0.0 for score in result["field_confidence"].values())
    assert all(flag is False for flag in result["grounding"].values())
    assert all(val is None for val in result["evidence"].values())
    assert result["extraction_warnings"][0].startswith("Extraction failed:")


def test_extract_invoice_llm_error_returns_failure_payload() -> None:
    """Verify LLMError returns a safe failure payload with 'Extraction failed:' prefix."""
    err = LLMError("MISSING_API_KEY", "GEMINI_API_KEY is missing", provider="gemini")
    with patch("extraction.reader.ask_llm", side_effect=err):
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0001.pdf"))

    assert result["total"] is None
    assert result["line_items"] == []
    assert result["extraction_warnings"][0].startswith("Extraction failed:")
    assert all(score == 0.0 for score in result["field_confidence"].values())


def test_extract_invoice_ungrounded_gstin_gets_zero_confidence_and_false() -> None:
    """Verify an invented GSTIN not found in PDF text keeps value but gets 0.0 and false."""
    llm_dict = _truth_to_llm_dict("invoice_0001.pdf")
    llm_dict["vendor_gstin"] = "27ZZZZZ9999Z1Z9"
    with patch("extraction.reader.ask_llm", return_value=json.dumps(llm_dict)):
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0001.pdf"))

    assert result["vendor_gstin"] == "27ZZZZZ9999Z1Z9"
    assert result["field_confidence"]["vendor_gstin"] == 0.0
    assert result["grounding"]["vendor_gstin"] is False
    assert result["evidence"]["vendor_gstin"] is None
    assert any("Vendor GSTIN could not be verified" in w for w in result["extraction_warnings"])


def test_extract_invoice_0035_null_po_and_exact_warning() -> None:
    """Verify invoice_0035 preserves null po_number and exact warning."""
    llm_json = _truth_to_llm_json("invoice_0035.pdf")
    with patch("extraction.reader.ask_llm", return_value=llm_json):
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0035.pdf"))

    assert result["po_number"] is None
    assert result["field_confidence"]["po_number"] == 0.0
    assert result["grounding"]["po_number"] is False
    assert result["evidence"]["po_number"] is None
    assert "PO number is not printed on the invoice." in result["extraction_warnings"]


def test_extract_invoice_0038_preserves_13_char_gstin() -> None:
    """Verify invoice_0038 keeps its malformed 13-character GSTIN verbatim."""
    llm_json = _truth_to_llm_json("invoice_0038.pdf")
    with patch("extraction.reader.ask_llm", return_value=llm_json):
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0038.pdf"))

    assert result["vendor_gstin"] == "27ABCDE1234F1"
    assert len(result["vendor_gstin"]) == 13
    assert result["grounding"]["vendor_gstin"] is True
    assert result["field_confidence"]["vendor_gstin"] == 1.0


def test_extract_invoice_0039_preserves_printed_total() -> None:
    """Verify invoice_0039 preserves printed total '11170.00' verbatim."""
    llm_json = _truth_to_llm_json("invoice_0039.pdf")
    with patch("extraction.reader.ask_llm", return_value=llm_json):
        result = reader.extract_invoice(str(INVOICES_DIR / "invoice_0039.pdf"))

    assert result["subtotal"] == "10400.00"
    assert result["tax_amount"] == "520.00"
    assert result["total"] == "11170.00"
    assert result["grounding"]["total"] is True


def test_cache_hit_skips_llm_and_overrides_caller_ids() -> None:
    """Verify cache hit makes no second LLM call and applies caller invoice_id/file_name."""
    llm_json = _truth_to_llm_json("invoice_0001.pdf")
    pdf_path = str(INVOICES_DIR / "invoice_0001.pdf")

    with patch("extraction.reader.ask_llm", return_value=llm_json) as mock_llm:
        first = reader.extract_invoice(pdf_path)
        second = reader.extract_invoice(
            pdf_path,
            invoice_id="INV-CUSTOM-999",
            file_name="/upload/dir/renamed.pdf",
        )

    assert mock_llm.call_count == 1
    assert first["invoice_id"] == "INV-DEMO-0001"
    assert second["invoice_id"] == "INV-CUSTOM-999"
    assert second["file_name"] == "renamed.pdf"


def test_failure_payload_is_never_cached() -> None:
    """Verify failed extractions are not saved to cache and retry on next call."""
    pdf_path = str(INVOICES_DIR / "invoice_0001.pdf")
    valid = _truth_to_llm_json("invoice_0001.pdf")

    with patch("extraction.reader.ask_llm", side_effect=LLMError("TIMEOUT", "timed out")):
        failed = reader.extract_invoice(pdf_path)
    assert failed["extraction_warnings"][0].startswith("Extraction failed:")
    assert list(reader.CACHE_DIR.glob("*.json")) == []

    with patch("extraction.reader.ask_llm", return_value=valid) as mock_llm:
        recovered = reader.extract_invoice(pdf_path)
    assert mock_llm.call_count == 1
    assert recovered["invoice_number"] == "KIC/2026/1001"


def test_changed_file_bytes_miss_cache(tmp_path: Path) -> None:
    """Verify modifying PDF bytes produces a new fingerprint and misses cache."""
    copy_pdf = tmp_path / "copy_0001.pdf"
    copy_pdf.write_bytes((INVOICES_DIR / "invoice_0001.pdf").read_bytes())
    llm_json = _truth_to_llm_json("invoice_0001.pdf")

    with patch("extraction.reader.ask_llm", return_value=llm_json) as mock_llm:
        reader.extract_invoice(str(copy_pdf))
        copy_pdf.write_bytes(copy_pdf.read_bytes() + b"\n% extra comment")
        reader.extract_invoice(str(copy_pdf))

    assert mock_llm.call_count == 2


def test_changed_prompt_hash_misses_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify a changed prompt hash invalidates cached extractions."""
    pdf_path = str(INVOICES_DIR / "invoice_0001.pdf")
    llm_json = _truth_to_llm_json("invoice_0001.pdf")

    with patch("extraction.reader.ask_llm", return_value=llm_json) as mock_llm:
        monkeypatch.setattr(reader, "get_prompt_hash", lambda: "hash-v1")
        reader.extract_invoice(pdf_path)
        monkeypatch.setattr(reader, "get_prompt_hash", lambda: "hash-v2")
        reader.extract_invoice(pdf_path)

    assert mock_llm.call_count == 2


def test_file_name_never_contains_directory_path() -> None:
    """Verify returned file_name is always reduced to a base filename."""
    llm_json = _truth_to_llm_json("invoice_0001.pdf")
    with patch("extraction.reader.ask_llm", return_value=llm_json):
        res1 = reader.extract_invoice(
            str(INVOICES_DIR / "invoice_0001.pdf"),
            file_name="/some/nested/path/uploaded_bill.pdf",
        )
        res2 = reader.extract_invoice(str(INVOICES_DIR / "invoice_0001.pdf"))

    assert res1["file_name"] == "uploaded_bill.pdf"
    assert "/" not in res1["file_name"]
    assert res2["file_name"] == "invoice_0001.pdf"
    assert "/" not in res2["file_name"]


def test_no_digits_filename_derives_hash_invoice_id(tmp_path: Path) -> None:
    """Verify filename with no digits derives INV-DEMO-<8 hex> from file hash."""
    no_digit_pdf = tmp_path / "supplier_bill.pdf"
    no_digit_pdf.write_bytes((INVOICES_DIR / "invoice_0001.pdf").read_bytes())
    llm_json = _truth_to_llm_json("invoice_0001.pdf")

    with patch("extraction.reader.ask_llm", return_value=llm_json):
        result = reader.extract_invoice(str(no_digit_pdf))

    assert result["file_name"] == "supplier_bill.pdf"
    assert result["invoice_id"].startswith("INV-DEMO-")
    assert len(result["invoice_id"]) == len("INV-DEMO-") + 8
