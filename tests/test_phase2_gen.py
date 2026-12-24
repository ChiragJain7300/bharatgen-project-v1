"""Tests for Phase 2 synthetic triplet generator, ReportLab templates, and degradation suite."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from auditor.decide import build_decision_payload
from auditor.degrade import degrade_image
from auditor.rules import evaluate_rules
from auditor.schema import ExtractionResult
from gen.generate import SCENARIOS, generate_dataset


def test_generate_dataset_creates_pdfs_and_matches_expected_decisions(tmp_path: Path):
    manifest = generate_dataset(tmp_path, seed=123, count_per_scenario=1)
    assert manifest["count"] == len(SCENARIOS)
    assert (tmp_path / "manifest.json").exists()

    for case in manifest["cases"]:
        assert (tmp_path / case["files"]["po"]).stat().st_size > 500
        assert (tmp_path / case["files"]["invoice"]).stat().st_size > 500
        if case["files"]["challan"] is not None:
            assert (tmp_path / case["files"]["challan"]).stat().st_size > 500

        gt = case["ground_truth"]
        po = ExtractionResult.model_validate(gt["po"])
        challan = ExtractionResult.model_validate(gt["challan"]) if gt["challan"] else None
        invoice = ExtractionResult.model_validate(gt["invoice"])

        ocr_cv = {
            "doc_number": invoice.doc_number,
            "po_reference": invoice.po_reference,
            "supplier_gstin": invoice.supplier_gstin,
            "buyer_gstin": invoice.buyer_gstin,
            "taxable_subtotal": invoice.taxable_subtotal,
            "grand_total": invoice.grand_total,
        }
        results = evaluate_rules(po, challan, invoice, ocr_cross_view=ocr_cv)
        payload = build_decision_payload(results, quality_ok=True, extraction_ok=True, injection_detected=False)
        assert payload.decision == case["expected_decision"], f"{case['case_id']}: got {payload.decision}, reasons={payload.reasons}"


def test_degrade_profiles_produce_valid_rgb_images():
    img = Image.new("RGB", (400, 560), color="white")
    for profile in ("none", "mild", "heavy", "stamp", "skew"):
        out = degrade_image(img, profile=profile, seed=7)
        assert out.mode == "RGB"
        assert out.size[0] >= 400 and out.size[1] >= 560
