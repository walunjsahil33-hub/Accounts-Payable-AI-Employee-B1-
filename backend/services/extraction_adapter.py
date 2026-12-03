"""Bridge to Person B's extraction module (single integration point)."""
import json
import os

from backend.db import BASE_DIR


class ExtractionUnavailable(Exception):
    """Extraction could not produce a payload. Messages must be safe to log."""


def _ground_truth_stub(file_name: str) -> dict:
    # DEV/TEST ONLY: enabled with USE_GROUND_TRUTH_STUB=1. Never use at runtime.
    with open(BASE_DIR / "data" / "ground_truth.json", encoding="utf-8") as f:
        gt = json.load(f)
    items = gt if isinstance(gt, list) else list(gt.values())
    for entry in items:
        if isinstance(entry, dict) and entry.get("file_name") == file_name:
            return dict(entry["expected_extraction"])
    raise ExtractionUnavailable("No stub data for this file.")


def extract_for_invoice(row) -> dict:
    try:
        from extraction.reader import extract_invoice
    except ImportError:
        extract_invoice = None

    if extract_invoice is not None:
        try:
            result = extract_invoice(
                row["stored_path"],
                invoice_id=row["invoice_id"],
                file_name=row["file_name"],
            )
        except Exception as exc:
            raise ExtractionUnavailable(f"Extractor failed: {type(exc).__name__}") from exc

        payload = result.model_dump() if hasattr(result, "model_dump") else dict(result)

        warnings = payload.get("extraction_warnings") or []
        if warnings and str(warnings[0]).startswith("Extraction failed:"):
            raise ExtractionUnavailable("Extractor reported a failure.")
    elif os.getenv("USE_GROUND_TRUTH_STUB") == "1":
        payload = _ground_truth_stub(row["file_name"])
    else:
        raise ExtractionUnavailable("Extraction module is not available.")

    payload["invoice_id"] = row["invoice_id"]
    payload["file_name"] = row["file_name"]
    for key, default in (
        ("line_items", []),
        ("field_confidence", {}),
        ("grounding", {}),
        ("evidence", {}),
        ("extraction_warnings", []),
    ):
        if payload.get(key) is None:
            payload[key] = default
    return payload