"""Pydantic v2 schemas for extracted procurement documents, rule results, and decisions."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DocType = Literal["PO", "CHALLAN", "INVOICE"]
RuleStatus = Literal["PASS", "FAIL", "SKIP"]
DecisionLabel = Literal["AUTO_APPROVE", "BLOCK", "FLAG_FOR_HUMAN"]


class LineItem(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    sku: str | None = None
    description: str | None = None
    hsn: str | None = None
    qty: Decimal | None = None
    unit_price: Decimal | None = None
    tax_rate: Decimal | None = None
    line_total: Decimal | None = None


class ExtractionResult(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    doc_type: DocType
    doc_number: str | None = None
    po_reference: str | None = None
    doc_date: date | None = None
    supplier_name: str | None = None
    supplier_gstin: str | None = None
    buyer_gstin: str | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    taxable_subtotal: Decimal | None = None
    cgst_amount: Decimal | None = None
    sgst_amount: Decimal | None = None
    igst_amount: Decimal | None = None
    grand_total: Decimal | None = None
    raw_notes: str | None = None
    raw_ocr_text: str | None = None
    abstentions: list[str] = Field(default_factory=list)
    extraction_ok: bool = True


class RuleResult(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    rule_id: str
    name: str
    status: RuleStatus
    inputs_clean: bool = True
    message: str = ""
    expected: str | None = None
    actual: str | None = None
    delta: Decimal | None = None


class DecisionPayload(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    decision: DecisionLabel
    quality_ok: bool
    extraction_ok: bool
    injection_detected: bool
    rules: list[RuleResult]
    failed_rules: list[str] = Field(default_factory=list)
    skipped_rules: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
