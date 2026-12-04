"""Pure helper functions for formatting normalization, source grounding, and evidence."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

KEY_FIELDS = ("invoice_number", "vendor_gstin", "po_number", "total")

_FIELD_LABELS = {
    "invoice_number": "Invoice number",
    "vendor_gstin": "Vendor GSTIN",
    "po_number": "PO number",
    "total": "Total",
}

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%d-%b-%Y",
    "%b %d, %Y",
    "%B %d, %Y",
)

_CURRENCY_PREFIX_RE = re.compile(r"(?:INR|RS\.?|₹)", re.IGNORECASE)
_INR_CONTEXT_RE = re.compile(r"\bINR\b|\bRs\.?\b|₹", re.IGNORECASE)


def _compact(text: str) -> str:
    """Remove spaces and commas and lowercase for resilient source matching."""
    return re.sub(r"[\s,]+", "", text).lower()


def _trim_evidence(text: str, needle: str = "", max_len: int = 120) -> str:
    """Collapse extra whitespace and trim an evidence snippet to around max_len chars."""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return cleaned

    if needle:
        pos = cleaned.lower().find(needle.lower())
        if pos != -1:
            half = max_len // 2
            start = max(0, pos - half)
            end = min(len(cleaned), start + max_len)
            if end - start < max_len:
                start = max(0, end - max_len)
            snippet = cleaned[start:end].strip()
            if start > 0:
                snippet = "..." + snippet[3:]
            if end < len(cleaned):
                snippet = snippet[:-3] + "..."
            return snippet

    return cleaned[: max_len - 3].rstrip() + "..."


def normalize_optional_text(value: object) -> str | None:
    """Return stripped text or None for empty/null-like/boolean values."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"null", "none", "n/a"}:
        return None
    return text


def normalize_money(value: object) -> str | None:
    """Format a monetary value as a two-decimal string using Decimal, without altering value."""
    text = normalize_optional_text(value)
    if text is None:
        return None

    cleaned = _CURRENCY_PREFIX_RE.sub("", text).replace(",", "").strip()
    if not cleaned:
        return None

    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return None

    if not amount.is_finite():
        return None

    return str(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def normalize_quantity(value: object) -> str | None:
    """Format a quantity as a plain numeric string without trailing '.00'."""
    text = normalize_optional_text(value)
    if text is None:
        return None

    cleaned = text.replace(",", "").strip()
    try:
        qty = Decimal(cleaned)
    except InvalidOperation:
        return None

    if not qty.is_finite():
        return None

    if qty == qty.to_integral_value():
        return str(qty.quantize(Decimal("1")))

    return format(qty.normalize(), "f").rstrip("0").rstrip(".")


def normalize_date(value: object) -> str | None:
    """Normalize a date string to ISO YYYY-MM-DD, returning None if unparseable."""
    text = normalize_optional_text(value)
    if text is None:
        return None

    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        pass

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue

    return None


def normalize_last4(value: object) -> str | None:
    """Normalize bank_account_last4 to 4 digits when cleanly present."""
    text = normalize_optional_text(value)
    if text is None:
        return None

    if re.fullmatch(r"\d{4}", text):
        return text

    match = re.search(r"(?:[xX*\s-]+)(\d{4})$", text)
    if match:
        return match.group(1)

    return None


def resolve_currency(currency: object, source_text: str) -> tuple[str | None, bool]:
    """Return (currency_code, was_defaulted) using INR only if document context establishes it."""
    text = normalize_optional_text(currency)
    if text is not None:
        return text.upper(), False

    if _INR_CONTEXT_RE.search(source_text):
        return "INR", True

    return None, False


def _candidate_values(field: str, value: str) -> list[str]:
    """Return candidate string forms to search in the source text."""
    candidates = [value]
    if field == "total" and value.endswith(".00"):
        candidates.append(value[:-3])
    return candidates


def find_evidence_snippet(field: str, value: str, source_text: str) -> str | None:
    """Search source_text for value (ignoring spaces/commas/case) and return a short snippet."""
    if not value or not source_text:
        return None

    candidates = _candidate_values(field, value)
    lines = source_text.splitlines()

    for line in lines:
        compact_line = _compact(line)
        if not compact_line:
            continue
        for candidate in candidates:
            if _compact(candidate) in compact_line:
                return _trim_evidence(line, needle=candidate)

    compact_full = _compact(source_text)
    for candidate in candidates:
        if _compact(candidate) in compact_full:
            return _trim_evidence(source_text, needle=candidate)

    return None


def evaluate_grounding(
    fields: dict[str, str | None],
    source_text: str,
) -> tuple[dict[str, float], dict[str, bool], dict[str, str | None], list[str]]:
    """Compute field_confidence, grounding, evidence, and warnings for key fields."""
    field_confidence: dict[str, float] = {}
    grounding: dict[str, bool] = {}
    evidence: dict[str, str | None] = {}
    warnings: list[str] = []

    for field in KEY_FIELDS:
        value = fields.get(field)
        if value is None:
            field_confidence[field] = 0.0
            grounding[field] = False
            evidence[field] = None
            if field == "po_number":
                warnings.append("PO number is not printed on the invoice.")
            else:
                warnings.append(f"{_FIELD_LABELS[field]} is not printed on the invoice.")
            continue

        snippet = find_evidence_snippet(field, value, source_text)
        if snippet is not None:
            field_confidence[field] = 1.0
            grounding[field] = True
            evidence[field] = snippet
        else:
            field_confidence[field] = 0.0
            grounding[field] = False
            evidence[field] = None
            warnings.append(f"{_FIELD_LABELS[field]} could not be verified in the source text.")

    return field_confidence, grounding, evidence, warnings
