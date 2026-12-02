
from typing import Optional
from pydantic import BaseModel, Field


class InvoiceLineItem(BaseModel):
    description: str
    quantity: Optional[str] = None
    unit_price: Optional[str] = None
    tax_rate: Optional[str] = None
    line_total: Optional[str] = None


class ExtractionPayload(BaseModel):
    invoice_id: str
    file_name: str

    vendor_name: Optional[str] = None
    vendor_gstin: Optional[str] = None
    invoice_number: Optional[str] = None

    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    po_number: Optional[str] = None

    line_items: list[InvoiceLineItem] = Field(
        default_factory=list
    )

    subtotal: Optional[str] = None
    tax_amount: Optional[str] = None
    total: Optional[str] = None

    bank_account_last4: Optional[str] = None
    currency: str = "INR"

    field_confidence: dict[str, float] = Field(
        default_factory=dict
    )

    grounding: dict[str, bool] = Field(
        default_factory=dict
    )

    evidence: dict[str, str] = Field(
        default_factory=dict
    )

    extraction_warnings: list[str] = Field(
        default_factory=list
    )


class RuleResult(BaseModel):
    code: str
    passed: bool
    severity: str
    message: str


class DecisionResponse(BaseModel):
    invoice_id: str
    decision: str
    status: str

    reasons: list[str] = Field(
        default_factory=list
    )

    rule_results: list[RuleResult] = Field(
        default_factory=list
    )

    required_approver: Optional[str] = None

    payment_schedule: Optional[dict] = None


class ReviewRequest(BaseModel):
    reviewer: str
    outcome: str
    comment: Optional[str] = None
