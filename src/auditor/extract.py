"""Dual-pass extraction (ocr3_v1 + kv_json_v1), abstention parsing, and 1x crop retry."""

from __future__ import annotations

import io
import json
import re
from decimal import Decimal
from typing import Any

from PIL import Image

from auditor.crop import crop_band
from auditor.normalize import parse_date, parse_decimal
from auditor.patram import DiskCacheClient, load_prompts_config
from auditor.schema import DocType, ExtractionResult, LineItem

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)
_UNCLEAR_RE = re.compile(r"\[UNCLEAR\]", re.IGNORECASE)
_CRITICAL_FIELDS = ("doc_number", "po_reference", "supplier_gstin", "buyer_gstin", "taxable_subtotal", "grand_total")


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = raw_text.strip()
    m = _CODE_FENCE_RE.search(text)
    candidate = m.group(1) if m else text
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                parsed = json.loads(candidate[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _parse_line_items(raw_items: Any) -> list[LineItem]:
    if not isinstance(raw_items, list):
        return []
    out: list[LineItem] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        out.append(
            LineItem(
                sku=str(entry["sku"]).strip() if entry.get("sku") not in (None, "") else None,
                description=str(entry["description"]).strip() if entry.get("description") not in (None, "") else None,
                hsn=str(entry["hsn"]).strip() if entry.get("hsn") not in (None, "") else None,
                qty=parse_decimal(entry.get("qty")),
                unit_price=parse_decimal(entry.get("unit_price")),
                tax_rate=parse_decimal(entry.get("tax_rate")),
                line_total=parse_decimal(entry.get("line_total")),
            )
        )
    return out


def parse_kv_json(raw_kv_text: str, doc_type: DocType, *, raw_ocr_text: str | None = None) -> ExtractionResult:
    """Parse Patram kv_json_v1 output into an ExtractionResult, recording abstentions."""
    data = _extract_json_object(raw_kv_text)
    if data is None:
        return ExtractionResult(
            doc_type=doc_type,
            raw_ocr_text=raw_ocr_text,
            abstentions=["kv_json_parse_error"],
            extraction_ok=False,
        )

    abstentions: list[str] = []
    if raw_ocr_text and _UNCLEAR_RE.search(raw_ocr_text):
        abstentions.append("ocr_contains_unclear")

    for field in _CRITICAL_FIELDS:
        if data.get(field) in (None, "", "[UNCLEAR]"):
            if doc_type != "INVOICE" and field in ("taxable_subtotal", "grand_total", "supplier_gstin", "buyer_gstin"):
                continue
            abstentions.append(f"missing_{field}")

    return ExtractionResult(
        doc_type=doc_type,
        doc_number=str(data["doc_number"]).strip() if data.get("doc_number") not in (None, "") else None,
        po_reference=str(data["po_reference"]).strip() if data.get("po_reference") not in (None, "") else None,
        doc_date=parse_date(data.get("doc_date")),
        supplier_name=str(data["supplier_name"]).strip() if data.get("supplier_name") not in (None, "") else None,
        supplier_gstin=str(data["supplier_gstin"]).strip() if data.get("supplier_gstin") not in (None, "") else None,
        buyer_gstin=str(data["buyer_gstin"]).strip() if data.get("buyer_gstin") not in (None, "") else None,
        line_items=_parse_line_items(data.get("line_items")),
        taxable_subtotal=parse_decimal(data.get("taxable_subtotal")),
        cgst_amount=parse_decimal(data.get("cgst_amount")),
        sgst_amount=parse_decimal(data.get("sgst_amount")),
        igst_amount=parse_decimal(data.get("igst_amount")),
        grand_total=parse_decimal(data.get("grand_total")),
        raw_notes=str(data["raw_notes"]).strip() if data.get("raw_notes") not in (None, "") else None,
        raw_ocr_text=raw_ocr_text,
        abstentions=abstentions,
        extraction_ok=len(abstentions) == 0,
    )


def _image_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def extract_dual_pass(
    img: Image.Image,
    doc_type: DocType,
    client: DiskCacheClient,
    *,
    prompts: dict[str, Any] | None = None,
    retry_on_abstention: bool = True,
) -> tuple[ExtractionResult, list[tuple[int, int, int, int]]]:
    """Run ocr3_v1 + kv_json_v1 passes and optionally perform 1x crop-and-re-read on abstention."""
    prompt_cfg = prompts or load_prompts_config()
    img_bytes = _image_to_png_bytes(img)

    ocr_prompt = prompt_cfg["ocr3_v1"]
    kv_prompt = prompt_cfg["kv_json_v1"]
    raw_ocr = client.call(img_bytes, ocr_prompt["version"], ocr_prompt["prompt"])
    raw_kv = client.call(img_bytes, kv_prompt["version"], kv_prompt["prompt"])

    result = parse_kv_json(raw_kv, doc_type, raw_ocr_text=raw_ocr)
    crop_boxes: list[tuple[int, int, int, int]] = []

    if retry_on_abstention and not result.extraction_ok:
        crop_prompt = prompt_cfg["crop_v1"]
        band = "totals" if any("total" in a for a in result.abstentions) else "header"
        cropped, bbox = crop_band(img, band)
        crop_boxes.append(bbox)
        crop_text = client.call(_image_to_png_bytes(cropped), crop_prompt["version"], crop_prompt["prompt"])
        if crop_text and not _UNCLEAR_RE.search(crop_text):
            merged_notes = f"{result.raw_ocr_text or ''}\n[CROP:{band}] {crop_text}".strip()
            result.raw_ocr_text = merged_notes

    return result, crop_boxes
