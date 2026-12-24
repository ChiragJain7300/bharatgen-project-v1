"""CLI: audit a synthetic manifest or input folder and write decisions.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from auditor.decide import build_decision_payload
from auditor.rules import evaluate_rules
from auditor.schema import ExtractionResult


def audit_manifest(manifest_path: Path, out_path: Path) -> list[dict]:
    """Run the deterministic 3-way auditor over a manifest.json and persist decisions.json."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    seen_invoices: set[tuple[str, str]] = set()
    outputs: list[dict] = []

    for case in manifest["cases"]:
        gt = case["ground_truth"]
        po = ExtractionResult.model_validate(gt["po"]) if gt.get("po") else None
        challan = ExtractionResult.model_validate(gt["challan"]) if gt.get("challan") else None
        invoice = ExtractionResult.model_validate(gt["invoice"])

        ocr_cv = {
            "doc_number": invoice.doc_number,
            "po_reference": invoice.po_reference,
            "supplier_gstin": invoice.supplier_gstin,
            "buyer_gstin": invoice.buyer_gstin,
            "taxable_subtotal": invoice.taxable_subtotal,
            "grand_total": invoice.grand_total,
        }
        results = evaluate_rules(po, challan, invoice, seen_invoice_keys=seen_invoices, ocr_cross_view=ocr_cv)
        payload = build_decision_payload(results, quality_ok=True, extraction_ok=invoice.extraction_ok, injection_detected=False)

        if invoice.supplier_gstin and invoice.doc_number:
            seen_invoices.add((invoice.supplier_gstin.strip().upper(), invoice.doc_number.strip().upper()))

        outputs.append(
            {
                "case_id": case["case_id"],
                "scenario": case["scenario"],
                "expected_decision": case.get("expected_decision"),
                "files": case.get("files", {}),
                "payload": payload.model_dump(mode="json"),
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(outputs, indent=2), encoding="utf-8")
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Procurement Auditor on a dataset directory.")
    parser.add_argument("input_dir", type=Path, help="Directory containing manifest.json")
    parser.add_argument("--out", type=Path, default=Path("results/decisions.json"), help="Output decisions JSON path")
    args = parser.parse_args()

    manifest_path = args.input_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Expected manifest.json in {args.input_dir}")

    outputs = audit_manifest(manifest_path, args.out)
    print(f"Wrote {len(outputs)} audited decisions to {args.out}")


if __name__ == "__main__":
    main()
