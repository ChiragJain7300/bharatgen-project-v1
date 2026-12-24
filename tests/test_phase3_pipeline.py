"""Unit tests for Phase 3: quality gates, SHA-256 disk cache, cropper, dual-pass extract, pairing."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from auditor.crop import crop_all_bands, crop_band
from auditor.extract import extract_dual_pass, parse_kv_json
from auditor.pairing import pair_documents
from auditor.patram import CacheMissError, DiskCacheClient, cache_key
from auditor.quality import check_image_quality
from auditor.schema import ExtractionResult


def _text_page() -> Image.Image:
    img = Image.new("RGB", (600, 800), color="white")
    draw = ImageDraw.Draw(img)
    for y in range(40, 740, 30):
        draw.line((40, y, 560, y), fill="black", width=3)
    return img


def test_quality_gates_blank_dark_and_clean():
    blank = Image.new("RGB", (400, 400), color="white")
    assert not check_image_quality(blank).quality_ok
    assert check_image_quality(blank).is_blank

    dark = Image.new("RGB", (400, 400), color=(10, 10, 10))
    assert not check_image_quality(dark).quality_ok

    clean = _text_page()
    rep = check_image_quality(clean)
    assert rep.quality_ok
    assert not rep.is_blank


def test_disk_cache_keying_and_replay(tmp_path: Path):
    client = DiskCacheClient(cache_dir=tmp_path, live=False)
    img_bytes = b"fake-png-bytes"
    k1 = cache_key(img_bytes, "ocr3_v1")
    k2 = cache_key(img_bytes, "ocr3_v2")
    assert k1 != k2

    with pytest.raises(CacheMissError):
        client.call(img_bytes, "ocr3_v1", "prompt")

    client.put(img_bytes, "ocr3_v1", "cached-response")
    assert client.call(img_bytes, "ocr3_v1", "prompt") == "cached-response"


def test_crop_bands_return_valid_bboxes():
    img = _text_page()
    cropped, bbox = crop_band(img, "totals")
    assert cropped.size[0] > 0 and cropped.size[1] > 0
    assert bbox[2] <= img.size[0] and bbox[3] <= img.size[1]
    all_b = crop_all_bands(img)
    assert set(all_b.keys()) == {"header", "line_items", "totals"}


def test_parse_kv_json_handles_fences_and_abstentions():
    raw = '```json\n{"doc_type":"INVOICE","doc_number":"INV-1","po_reference":"PO-1","supplier_gstin":null,"buyer_gstin":"27AAACM9999K1Z0","taxable_subtotal":"1,000.00","grand_total":"1,180.00","line_items":[]}\n```'
    res = parse_kv_json(raw, "INVOICE", raw_ocr_text="Subtotal 1,000.00 [UNCLEAR]")
    assert not res.extraction_ok
    assert "missing_supplier_gstin" in res.abstentions
    assert "ocr_contains_unclear" in res.abstentions


class _FakeBackend:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def generate(self, image_bytes: bytes, prompt_version: str, prompt_text: str) -> str:
        self.calls.append(prompt_version)
        if prompt_version == "ocr3_v1":
            return "TAX INVOICE INV-1 PO-1 TOTAL 1180.00"
        if prompt_version == "kv_json_v1":
            return json.dumps(
                {
                    "doc_type": "INVOICE",
                    "doc_number": "INV-1",
                    "po_reference": "PO-1",
                    "supplier_gstin": None,  # triggers 1x crop retry
                    "buyer_gstin": "27AAACM9999K1Z0",
                    "taxable_subtotal": "1000.00",
                    "grand_total": "1180.00",
                    "line_items": [],
                }
            )
        return "27AABCK1234F1Z5"


def test_extract_dual_pass_triggers_crop_retry_on_abstention(tmp_path: Path):
    backend = _FakeBackend()
    client = DiskCacheClient(cache_dir=tmp_path, backend=backend, live=True)
    res, boxes = extract_dual_pass(_text_page(), "INVOICE", client)
    assert backend.calls == ["ocr3_v1", "kv_json_v1", "crop_v1"]
    assert len(boxes) == 1
    assert "[CROP:header]" in (res.raw_ocr_text or "")


def test_pairing_precedence():
    po = ExtractionResult(doc_type="PO", doc_number="PO-99")
    ch = ExtractionResult(doc_type="CHALLAN", doc_number="CH-99", po_reference="PO-99")
    inv_ref = ExtractionResult(doc_type="INVOICE", doc_number="INV-1", po_reference="PO-99")
    inv_fn = ExtractionResult(doc_type="INVOICE", doc_number="INV-2", po_reference=None)
    inv_un = ExtractionResult(doc_type="INVOICE", doc_number="INV-3", po_reference="PO-MISSING")

    matches = pair_documents(
        [(Path("case_a/po.pdf"), po)],
        [(Path("case_a/challan.pdf"), ch)],
        [
            (Path("other_dir/invoice.pdf"), inv_ref),
            (Path("case_a/invoice.pdf"), inv_fn),
            (Path("orphan/invoice.pdf"), inv_un),
        ],
    )
    assert [m.method for m in matches] == ["PO_REF", "FILENAME", "UNPAIRED"]
