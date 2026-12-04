"""PDF text extraction with Tesseract OCR fallback and structured invoice extraction.

Known limitation: OCR confidence scoring uses binary source grounding
(1.0 when grounded in extracted text, 0.0 when ungrounded) rather than
per-character Tesseract OCR confidence scores, and does not emit
OCR-specific extraction warnings.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path
import re
from typing import Any

from dotenv import load_dotenv
from PIL import Image
from pydantic import ValidationError
import pymupdf

from extraction.grounding import (
    KEY_FIELDS,
    evaluate_grounding,
    normalize_date,
    normalize_last4,
    normalize_money,
    normalize_optional_text,
    normalize_quantity,
    resolve_currency,
)
from extraction.llm import GEMINI_MODEL, GROQ_MODEL, LLMError, ask_llm
from extraction.prompts import build_extraction_prompt, get_prompt_hash
from extraction.schema import ExtractedInvoice, LLMInvoiceFields

try:
    import pytesseract
except ImportError:  # pragma: no cover - handled gracefully if not installed
    pytesseract = None

logger = logging.getLogger(__name__)

MIN_TEXT_CHARS = 50
OCR_DPI = 200
REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / "data" / "cache"

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _has_pdf_header(pdf_path: Path) -> bool:
    """Return True if the file begins with a PDF signature within the first 1024 bytes."""
    try:
        with pdf_path.open("rb") as handle:
            return b"%PDF-" in handle.read(1024)
    except OSError:
        return False


def _count_non_whitespace(text: str) -> int:
    """Return the number of non-whitespace characters in text."""
    return len("".join(text.split()))


def _extract_embedded_text(doc: pymupdf.Document) -> str:
    """Extract embedded text from all pages of an open PDF document."""
    page_texts: list[str] = []
    for page in doc:
        text = page.get_text("text")
        if text and text.strip():
            page_texts.append(text.strip())
    return "\n".join(page_texts)


def _ocr_page(page: pymupdf.Page, dpi: int) -> str:
    """Render one PDF page to an RGB image at the given DPI and run OCR."""
    if pytesseract is None:
        return ""

    pixmap = page.get_pixmap(dpi=dpi, alpha=False)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    try:
        text = pytesseract.image_to_string(image)
    finally:
        image.close()
    return text.strip()


def _extract_ocr_text(doc: pymupdf.Document, dpi: int = OCR_DPI) -> str:
    """Run Tesseract OCR across all pages of an open PDF document."""
    if pytesseract is None:
        logger.warning("pytesseract is not installed; skipping OCR fallback.")
        return ""

    ocr_errors: tuple[type[Exception], ...] = (OSError, RuntimeError, ValueError)
    tesseract_error = getattr(pytesseract, "TesseractError", None)
    if isinstance(tesseract_error, type) and issubclass(tesseract_error, Exception):
        ocr_errors = (*ocr_errors, tesseract_error)

    page_texts: list[str] = []
    for page_index, page in enumerate(doc, start=1):
        try:
            text = _ocr_page(page, dpi)
        except ocr_errors as exc:
            logger.warning("OCR failed on page %d: %s", page_index, exc)
            continue

        if text:
            page_texts.append(text)

    return "\n".join(page_texts)


def read_pdf_text(path: str) -> str:
    """Read text from a PDF, falling back to 200 DPI OCR for scanned pages.

    Returns an empty string if the file is missing, unreadable, encrypted,
    or if both embedded text extraction and OCR fail.
    """
    if not isinstance(path, str) or not path.strip():
        logger.warning("Invalid PDF path provided.")
        return ""

    pdf_path = Path(path)
    if not pdf_path.is_file():
        logger.warning("PDF file not found: %s", pdf_path.name)
        return ""

    if not _has_pdf_header(pdf_path):
        logger.warning("File is not a valid PDF: %s", pdf_path.name)
        return ""

    try:
        with pymupdf.open(pdf_path) as doc:
            if not doc.is_pdf:
                logger.warning("Document is not a valid PDF: %s", pdf_path.name)
                return ""

            if doc.needs_pass:
                logger.warning("PDF is password-protected: %s", pdf_path.name)
                return ""

            embedded_text = _extract_embedded_text(doc)
            if _count_non_whitespace(embedded_text) >= MIN_TEXT_CHARS:
                return embedded_text

            ocr_text = _extract_ocr_text(doc, dpi=OCR_DPI)
            return ocr_text or embedded_text
    except (pymupdf.EmptyFileError, pymupdf.FileDataError, OSError, RuntimeError, ValueError) as exc:
        logger.warning("Failed to read PDF %s: %s", pdf_path.name, exc)
        return ""


def _resolve_file_name(path: str, file_name: str | None) -> str:
    """Return a safe base filename, never a directory path."""
    if isinstance(file_name, str) and file_name.strip():
        return Path(file_name.strip()).name or "invoice.pdf"
    if isinstance(path, str) and path.strip():
        return Path(path.strip()).name or "invoice.pdf"
    return "invoice.pdf"


def _resolve_invoice_id(
    resolved_file_name: str,
    invoice_id: str | None,
    fingerprint: str | None,
) -> str:
    """Return caller-supplied invoice_id or derive an INV-DEMO-* placeholder."""
    if isinstance(invoice_id, str) and invoice_id.strip():
        return invoice_id.strip()

    stem = Path(resolved_file_name).stem
    digit_groups = re.findall(r"\d+", stem)
    if digit_groups:
        return f"INV-DEMO-{digit_groups[-1].zfill(4)}"

    suffix = (
        fingerprint[:8]
        if fingerprint
        else hashlib.sha256(resolved_file_name.encode("utf-8")).hexdigest()[:8]
    )
    return f"INV-DEMO-{suffix}"


def _read_pdf_fingerprint(path: str) -> str | None:
    """Return the SHA-256 hex digest of the PDF bytes, or None if unreadable."""
    if not isinstance(path, str) or not path.strip():
        return None
    pdf_path = Path(path)
    if not pdf_path.is_file():
        return None
    try:
        return hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    except OSError:
        return None


def _get_cache_meta() -> dict[str, str]:
    """Return prompt hash and active model name for cache invalidation."""
    load_dotenv()
    provider = (os.getenv("LLM_PROVIDER") or "gemini").strip().lower()
    model_name = GROQ_MODEL if provider == "groq" else GEMINI_MODEL
    return {
        "prompt_hash": get_prompt_hash(),
        "model": model_name,
    }


def _load_cached_payload(
    fingerprint: str | None,
    expected_meta: dict[str, str],
    invoice_id: str,
    file_name: str,
) -> dict[str, Any] | None:
    """Return validated cached payload when fingerprint and meta match."""
    if not fingerprint:
        return None

    cache_file = CACHE_DIR / f"{fingerprint}.json"
    if not cache_file.is_file():
        return None

    try:
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if not isinstance(cached, dict) or cached.get("meta") != expected_meta:
            return None
        payload = dict(cached["payload"])
        payload["invoice_id"] = invoice_id
        payload["file_name"] = file_name
        return ExtractedInvoice.model_validate(payload).model_dump()
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError, ValidationError):
        return None


def _save_cached_payload(
    fingerprint: str | None,
    meta: dict[str, str],
    payload: dict[str, Any],
) -> None:
    """Persist a validated successful extraction payload to CACHE_DIR."""
    if not fingerprint:
        return

    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file = CACHE_DIR / f"{fingerprint}.json"
        cache_file.write_text(
            json.dumps({"meta": meta, "payload": payload}, indent=2),
            encoding="utf-8",
        )
    except OSError as exc:
        logger.warning("Could not write extraction cache: %s", exc)


def _strip_code_fences(raw_text: str) -> str:
    """Remove leading and trailing Markdown code fences from an LLM response."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    return cleaned


def _parse_and_validate_llm_json(raw_text: str) -> LLMInvoiceFields:
    """Parse JSON from LLM output and validate the 12 raw invoice fields."""
    cleaned = _strip_code_fences(raw_text)
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Top-level JSON must be an object.")
    return LLMInvoiceFields.model_validate(parsed)


def _failure_payload(invoice_id: str, file_name: str, reason: str) -> dict[str, Any]:
    """Build a contract-valid failure payload without raising or inventing fields."""
    clean_reason = reason.strip() or "unable to extract invoice fields."
    warning = (
        clean_reason
        if clean_reason.startswith("Extraction failed:")
        else f"Extraction failed: {clean_reason}"
    )
    return ExtractedInvoice(
        invoice_id=invoice_id,
        file_name=file_name,
        vendor_name=None,
        vendor_gstin=None,
        invoice_number=None,
        invoice_date=None,
        due_date=None,
        po_number=None,
        line_items=[],
        subtotal=None,
        tax_amount=None,
        total=None,
        bank_account_last4=None,
        currency="INR",
        field_confidence={field: 0.0 for field in KEY_FIELDS},
        grounding={field: False for field in KEY_FIELDS},
        evidence={field: None for field in KEY_FIELDS},
        extraction_warnings=[warning],
    ).model_dump()


def _assemble_payload(
    llm_fields: LLMInvoiceFields,
    source_text: str,
    invoice_id: str,
    file_name: str,
) -> dict[str, Any]:
    """Normalize formatting, compute grounding/confidence/warnings, and validate."""
    warnings: list[str] = []

    currency, currency_defaulted = resolve_currency(llm_fields.currency, source_text)
    if currency is None:
        return _failure_payload(invoice_id, file_name, "currency could not be determined from the invoice.")
    if currency_defaulted:
        warnings.append("Currency was defaulted to INR for this demo.")

    normalized_items: list[dict[str, str | None]] = []
    for idx, item in enumerate(llm_fields.line_items, start=1):
        norm_item = {
            "description": normalize_optional_text(item.description),
            "quantity": normalize_quantity(item.quantity),
            "unit_price": normalize_money(item.unit_price),
            "tax_rate": normalize_money(item.tax_rate),
            "line_total": normalize_money(item.line_total),
        }
        missing_item_fields = [k for k, v in norm_item.items() if v is None]
        if missing_item_fields:
            warnings.append(
                f"Line item {idx} has missing or unreadable {', '.join(missing_item_fields)}."
            )
        normalized_items.append(norm_item)

    invoice_number = normalize_optional_text(llm_fields.invoice_number)
    vendor_gstin = normalize_optional_text(llm_fields.vendor_gstin)
    po_number = normalize_optional_text(llm_fields.po_number)
    total = normalize_money(llm_fields.total)

    field_confidence, grounding, evidence, grounding_warnings = evaluate_grounding(
        {
            "invoice_number": invoice_number,
            "vendor_gstin": vendor_gstin,
            "po_number": po_number,
            "total": total,
        },
        source_text,
    )
    warnings.extend(grounding_warnings)

    payload = {
        "invoice_id": invoice_id,
        "file_name": file_name,
        "vendor_name": normalize_optional_text(llm_fields.vendor_name),
        "vendor_gstin": vendor_gstin,
        "invoice_number": invoice_number,
        "invoice_date": normalize_date(llm_fields.invoice_date),
        "due_date": normalize_date(llm_fields.due_date),
        "po_number": po_number,
        "line_items": normalized_items,
        "subtotal": normalize_money(llm_fields.subtotal),
        "tax_amount": normalize_money(llm_fields.tax_amount),
        "total": total,
        "bank_account_last4": normalize_last4(llm_fields.bank_account_last4),
        "currency": currency,
        "field_confidence": field_confidence,
        "grounding": grounding,
        "evidence": evidence,
        "extraction_warnings": warnings,
    }
    return ExtractedInvoice.model_validate(payload).model_dump()


def extract_invoice(
    path: str,
    invoice_id: str | None = None,
    file_name: str | None = None,
) -> dict[str, Any]:
    """Extract structured invoice JSON from a PDF with caching, grounding, and safe fallbacks."""
    resolved_file_name = _resolve_file_name(path, file_name)
    fingerprint = _read_pdf_fingerprint(path)
    resolved_invoice_id = _resolve_invoice_id(resolved_file_name, invoice_id, fingerprint)

    try:
        meta = _get_cache_meta()
        cached_payload = _load_cached_payload(
            fingerprint,
            meta,
            resolved_invoice_id,
            resolved_file_name,
        )
        if cached_payload is not None:
            return cached_payload

        source_text = read_pdf_text(path)
        if not source_text.strip():
            return _failure_payload(
                resolved_invoice_id,
                resolved_file_name,
                "could not extract readable text from the PDF.",
            )

        base_prompt = build_extraction_prompt(source_text)
        llm_fields: LLMInvoiceFields | None = None
        last_error_reason = "invalid model output."

        for attempt in range(2):
            prompt = (
                base_prompt
                if attempt == 0
                else (
                    f"{base_prompt}\n\n"
                    f"Your previous response was invalid ({last_error_reason}). "
                    "Return ONLY valid JSON matching the exact 12 keys."
                )
            )
            try:
                raw_response = ask_llm(prompt)
            except LLMError as exc:
                safe_code = exc.code.lower().replace("_", " ")
                return _failure_payload(
                    resolved_invoice_id,
                    resolved_file_name,
                    f"LLM provider error ({safe_code}).",
                )

            try:
                llm_fields = _parse_and_validate_llm_json(raw_response)
                break
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_error_reason = type(exc).__name__

        if llm_fields is None:
            return _failure_payload(
                resolved_invoice_id,
                resolved_file_name,
                "LLM returned invalid JSON after retry.",
            )

        final_payload = _assemble_payload(
            llm_fields,
            source_text,
            resolved_invoice_id,
            resolved_file_name,
        )
        if not (
            final_payload["extraction_warnings"]
            and final_payload["extraction_warnings"][0].startswith("Extraction failed:")
        ):
            _save_cached_payload(fingerprint, meta, final_payload)
        return final_payload
    except Exception:
        logger.exception("Unexpected error while extracting invoice %s", resolved_file_name)
        return _failure_payload(
            resolved_invoice_id,
            resolved_file_name,
            "unexpected extraction error.",
        )
