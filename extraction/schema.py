"""Pydantic data models matching docs/DATA_CONTRACTS.md §3 for extracted invoices."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, StrictBool

_TWO_DECIMAL_PATTERN = re.compile(r"^-?\d+\.\d{2}$")
_QUANTITY_PATTERN = re.compile(r"^\d+(?:\.\d+)?$")
_ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_LAST4_PATTERN = re.compile(r"^\d{4}$")


def _validate_non_empty_str(value: object) -> str:
    """Ensure a string value is an actual non-empty string (use null for missing)."""
    if not isinstance(value, str):
        raise ValueError("Value must be a string.")
    stripped = value.strip()
    if not stripped:
        raise ValueError("String value cannot be empty; use null for missing values.")
    return stripped


def _validate_decimal_money(value: object) -> str:
    """Ensure monetary values are two-decimal strings without commas or currency symbols."""
    if not isinstance(value, str):
        raise ValueError("Monetary value must be a two-decimal string, not a float or int.")
    if not _TWO_DECIMAL_PATTERN.fullmatch(value):
        raise ValueError("Monetary value must match '0.00' format with no commas or symbols.")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal monetary value.") from exc
    if not parsed.is_finite():
        raise ValueError("Monetary value must be finite.")
    return value


def _validate_quantity_str(value: object) -> str:
    """Ensure line-item quantity is a plain numeric string, not a float or int."""
    if not isinstance(value, str):
        raise ValueError("Quantity must be a string, not a float or int.")
    if not _QUANTITY_PATTERN.fullmatch(value):
        raise ValueError("Quantity must be a plain numeric string without commas or units.")
    return value


def _validate_iso_date(value: object) -> str:
    """Ensure dates are valid ISO 8601 strings in YYYY-MM-DD format."""
    if not isinstance(value, str) or not _ISO_DATE_PATTERN.fullmatch(value):
        raise ValueError("Date must be a string in YYYY-MM-DD format.")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Date is not a valid calendar date.") from exc
    return value


def _validate_last4(value: object) -> str:
    """Ensure bank_account_last4 contains exactly four digits."""
    if not isinstance(value, str) or not _LAST4_PATTERN.fullmatch(value):
        raise ValueError("bank_account_last4 must be a four-digit string.")
    return value


def _validate_confidence_score(value: object) -> float:
    """Ensure field_confidence scores are numbers in [0.0, 1.0] (not booleans)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Confidence score must be a number between 0.0 and 1.0.")
    score = float(value)
    if not 0.0 <= score <= 1.0:
        raise ValueError("Confidence score must be between 0.0 and 1.0.")
    return score


NonEmptyStr = Annotated[str, BeforeValidator(_validate_non_empty_str)]
DecimalMoneyStr = Annotated[str, BeforeValidator(_validate_decimal_money)]
QuantityStr = Annotated[str, BeforeValidator(_validate_quantity_str)]
IsoDateStr = Annotated[str, BeforeValidator(_validate_iso_date)]
Last4Str = Annotated[str, BeforeValidator(_validate_last4)]
ConfidenceScore = Annotated[float, AfterValidator(_validate_confidence_score)]


class InvoiceLineItem(BaseModel):
    """Single extracted invoice line item matching docs/DATA_CONTRACTS.md §3."""

    model_config = ConfigDict(extra="forbid")

    description: NonEmptyStr | None = None
    quantity: QuantityStr | None = None
    unit_price: DecimalMoneyStr | None = None
    tax_rate: DecimalMoneyStr | None = None
    line_total: DecimalMoneyStr | None = None


class ExtractedInvoice(BaseModel):
    """Canonical extracted invoice payload matching docs/DATA_CONTRACTS.md §3."""

    model_config = ConfigDict(extra="forbid")

    invoice_id: NonEmptyStr
    file_name: NonEmptyStr
    vendor_name: NonEmptyStr | None
    vendor_gstin: NonEmptyStr | None
    invoice_number: NonEmptyStr | None
    invoice_date: IsoDateStr | None
    due_date: IsoDateStr | None = None
    po_number: NonEmptyStr | None = None
    line_items: list[InvoiceLineItem]
    subtotal: DecimalMoneyStr | None = None
    tax_amount: DecimalMoneyStr | None = None
    total: DecimalMoneyStr | None
    bank_account_last4: Last4Str | None = None
    currency: NonEmptyStr
    field_confidence: dict[str, ConfidenceScore]
    grounding: dict[str, StrictBool]
    evidence: dict[str, NonEmptyStr | None]
    extraction_warnings: list[NonEmptyStr]


class LLMLineItem(BaseModel):
    """Raw line item shape accepted from LLM JSON before formatting normalization."""

    model_config = ConfigDict(extra="forbid")

    description: str | None = None
    quantity: str | int | float | Decimal | None = None
    unit_price: str | int | float | Decimal | None = None
    tax_rate: str | int | float | Decimal | None = None
    line_total: str | int | float | Decimal | None = None


class LLMInvoiceFields(BaseModel):
    """Twelve invoice-only fields accepted from LLM JSON before post-processing."""

    model_config = ConfigDict(extra="forbid")

    vendor_name: str | None = None
    vendor_gstin: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    po_number: str | None = None
    line_items: list[LLMLineItem] = []
    subtotal: str | int | float | Decimal | None = None
    tax_amount: str | int | float | Decimal | None = None
    total: str | int | float | Decimal | None = None
    bank_account_last4: str | int | None = None
    currency: str | None = None
