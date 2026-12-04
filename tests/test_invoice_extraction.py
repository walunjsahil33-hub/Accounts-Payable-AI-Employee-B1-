"""Unit tests for extraction schema validation and extraction prompt building."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError
import pytest

from extraction.prompts import build_extraction_prompt
from extraction.schema import ExtractedInvoice

TRUTH_DIR = Path("data/truth")
TRUTH_FILES = sorted(TRUTH_DIR.glob("invoice_*.json"))


def test_truth_files_exist() -> None:
    """Verify all 40 synthetic truth JSON files are present for validation."""
    assert len(TRUTH_FILES) == 40


@pytest.mark.parametrize("truth_path", TRUTH_FILES, ids=lambda p: p.name)
def test_schema_accepts_every_truth_file(truth_path: Path) -> None:
    """Validate that ExtractedInvoice accepts every truth payload unchanged."""
    payload = json.loads(truth_path.read_text(encoding="utf-8"))
    model = ExtractedInvoice.model_validate(payload)
    assert model.invoice_id == payload["invoice_id"]
    assert model.file_name == payload["file_name"]
    assert model.total == payload["total"]
    assert model.model_dump() == payload


def test_schema_preserves_missing_po_in_invoice_0035() -> None:
    """Validate missing PO number stays null with 0.0 confidence and warning."""
    payload = json.loads((TRUTH_DIR / "invoice_0035.json").read_text(encoding="utf-8"))
    model = ExtractedInvoice.model_validate(payload)
    assert model.po_number is None
    assert model.field_confidence["po_number"] == 0.0
    assert model.grounding["po_number"] is False
    assert model.evidence["po_number"] is None
    assert model.extraction_warnings == ["PO number is not printed on the invoice."]


def test_schema_preserves_malformed_gstin_in_invoice_0038() -> None:
    """Validate invoice_0038 keeps its malformed 13-character GSTIN verbatim."""
    payload = json.loads((TRUTH_DIR / "invoice_0038.json").read_text(encoding="utf-8"))
    model = ExtractedInvoice.model_validate(payload)
    assert model.vendor_gstin is not None
    assert len(model.vendor_gstin) == 13
    assert model.vendor_gstin == payload["vendor_gstin"]


def test_schema_preserves_printed_total_in_invoice_0039() -> None:
    """Validate invoice_0039 keeps printed total '11170.00' without recalculation."""
    payload = json.loads((TRUTH_DIR / "invoice_0039.json").read_text(encoding="utf-8"))
    model = ExtractedInvoice.model_validate(payload)
    assert model.total == "11170.00"


def test_schema_rejects_float_money_and_invalid_formats() -> None:
    """Ensure floats, comma-formatted money, bad dates, and non-bool grounding fail."""
    base = json.loads((TRUTH_DIR / "invoice_0001.json").read_text(encoding="utf-8"))

    float_total = {**base, "total": 18880.0}
    with pytest.raises(ValidationError):
        ExtractedInvoice.model_validate(float_total)

    comma_total = {**base, "total": "18,880.00"}
    with pytest.raises(ValidationError):
        ExtractedInvoice.model_validate(comma_total)

    bad_date = {**base, "invoice_date": "08-10-2026"}
    with pytest.raises(ValidationError):
        ExtractedInvoice.model_validate(bad_date)

    non_bool_grounding = {**base, "grounding": {**base["grounding"], "total": "true"}}
    with pytest.raises(ValidationError):
        ExtractedInvoice.model_validate(non_bool_grounding)


def test_schema_accepts_nullable_line_item_tax_rate() -> None:
    """Validate that a line item with tax_rate set to null is accepted."""
    base = json.loads((TRUTH_DIR / "invoice_0001.json").read_text(encoding="utf-8"))
    item_with_null_tax = {**base["line_items"][0], "tax_rate": None}
    payload = {**base, "line_items": [item_with_null_tax]}
    model = ExtractedInvoice.model_validate(payload)
    assert model.line_items[0].tax_rate is None


def test_schema_rejects_single_decimal_money_value() -> None:
    """Validate that '12.5' (missing trailing zero) is rejected as a money value."""
    base = json.loads((TRUTH_DIR / "invoice_0001.json").read_text(encoding="utf-8"))

    with pytest.raises(ValidationError):
        ExtractedInvoice.model_validate({**base, "total": "12.5"})

    bad_item = {**base["line_items"][0], "unit_price": "12.5"}
    with pytest.raises(ValidationError):
        ExtractedInvoice.model_validate({**base, "line_items": [bad_item]})


def test_build_extraction_prompt_contains_rules_and_invoice_text() -> None:
    """Verify prompt includes the invoice text and strict extraction instructions."""
    prompt = build_extraction_prompt("Invoice No: FV-2026-0001\nTotal: INR 2950.00")
    assert "Invoice No: FV-2026-0001" in prompt
    assert "YYYY-MM-DD" in prompt
    assert "null" in prompt
    assert "Do NOT return invoice_id, file_name, field_confidence, grounding, evidence, extraction_warnings" in prompt
    assert "never repair, pad, normalize, or correct" in prompt

    with pytest.raises(ValueError):
        build_extraction_prompt("   ")
