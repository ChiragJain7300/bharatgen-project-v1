"""Deterministic R1–R16 verification rules returning PASS / FAIL / SKIP."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from auditor.gst import allowed_gst_slabs, gstin_state_code, is_valid_gstin, normalize_gstin
from auditor.normalize import normalize_token, parse_decimal
from auditor.schema import ExtractionResult, LineItem, RuleResult

DEFAULT_RULES_PATH = Path(__file__).resolve().parents[2] / "config" / "rules.yaml"
ZERO = Decimal("0")


def load_rules_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or DEFAULT_RULES_PATH
    with cfg_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _match_key(item: LineItem) -> str | None:
    """Strict unambiguous match key: normalized SKU first, else normalized description."""
    sku = normalize_token(item.sku)
    if sku:
        return f"SKU:{sku}"
    desc = normalize_token(item.description)
    if desc:
        return f"DESC:{desc}"
    return None


def _index_line_items(items: list[LineItem]) -> tuple[dict[str, LineItem] | None, str | None]:
    """Index line items by match key. Returns (None, reason) if any key is missing or duplicated."""
    index: dict[str, LineItem] = {}
    for item in items:
        key = _match_key(item)
        if key is None:
            return None, "Line item missing both SKU and description"
        if key in index:
            return None, f"Ambiguous duplicate line item key: {key}"
        index[key] = item
    return index, None


def _skip(rule_id: str, name: str, message: str, *, inputs_clean: bool = False) -> RuleResult:
    return RuleResult(rule_id=rule_id, name=name, status="SKIP", inputs_clean=inputs_clean, message=message)


def _pass(rule_id: str, name: str, message: str = "OK") -> RuleResult:
    return RuleResult(rule_id=rule_id, name=name, status="PASS", inputs_clean=True, message=message)


def _fail(
    rule_id: str,
    name: str,
    message: str,
    *,
    inputs_clean: bool = True,
    expected: str | None = None,
    actual: str | None = None,
    delta: Decimal | None = None,
) -> RuleResult:
    return RuleResult(
        rule_id=rule_id,
        name=name,
        status="FAIL",
        inputs_clean=inputs_clean,
        message=message,
        expected=expected,
        actual=actual,
        delta=delta,
    )


def evaluate_rules(
    po: ExtractionResult | None,
    challan: ExtractionResult | None,
    invoice: ExtractionResult,
    *,
    config: dict[str, Any] | None = None,
    seen_invoice_keys: set[tuple[str, str]] | None = None,
    ocr_cross_view: dict[str, Decimal | str | None] | None = None,
) -> list[RuleResult]:
    """Run deterministic rules R1–R16 against a PO/Challan/Invoice triplet."""
    cfg = config or load_rules_config()
    tol = cfg["tolerances"]
    amount_tol = parse_decimal(tol["amount_abs"]) or Decimal("1.00")
    tax_tol = parse_decimal(tol["tax_abs"]) or Decimal("1.00")
    qty_tol = parse_decimal(tol["qty_abs"]) or Decimal("0.00")
    price_tol = parse_decimal(tol["unit_price_abs"]) or Decimal("0.01")
    valid_states = set(cfg.get("state_codes", {}).keys())
    valid_hsn_lengths = set(cfg["gst"].get("valid_hsn_lengths", [4, 6, 8]))
    injection_patterns = [p.lower() for p in cfg.get("injection_patterns", [])]

    inv_idx, inv_idx_err = _index_line_items(invoice.line_items) if invoice.line_items else (None, "No invoice line items")
    po_idx, po_idx_err = _index_line_items(po.line_items) if (po and po.line_items) else (None, "No PO line items")
    ch_idx, ch_idx_err = _index_line_items(challan.line_items) if (challan and challan.line_items) else (None, "No challan line items")

    results: list[RuleResult] = []

    # R1: Quantity billed vs. challan received
    if challan is None:
        results.append(_skip("R1", "Qty billed vs received", "Challan missing"))
    elif inv_idx is None or ch_idx is None:
        results.append(_skip("R1", "Qty billed vs received", inv_idx_err or ch_idx_err or "Cannot align line items"))
    else:
        bad = []
        skipped = False
        for key, inv_item in inv_idx.items():
            ch_item = ch_idx.get(key)
            if ch_item is None or inv_item.qty is None or ch_item.qty is None:
                skipped = True
                bad.append(f"{key}: missing on challan or qty null")
                break
            diff = inv_item.qty - ch_item.qty
            if abs(diff) > qty_tol:
                bad.append(f"{key}: billed {inv_item.qty} vs received {ch_item.qty}")
        if skipped:
            results.append(_skip("R1", "Qty billed vs received", bad[0]))
        elif bad:
            results.append(_fail("R1", "Qty billed vs received", "; ".join(bad)))
        else:
            results.append(_pass("R1", "Qty billed vs received"))

    # R2: PO unit price match
    if po is None:
        results.append(_skip("R2", "PO unit price match", "PO missing"))
    elif inv_idx is None or po_idx is None:
        results.append(_skip("R2", "PO unit price match", inv_idx_err or po_idx_err or "Cannot align line items"))
    else:
        bad = []
        skipped = False
        for key, inv_item in inv_idx.items():
            po_item = po_idx.get(key)
            if po_item is None or inv_item.unit_price is None or po_item.unit_price is None:
                skipped = True
                bad.append(f"{key}: missing on PO or unit_price null")
                break
            diff = inv_item.unit_price - po_item.unit_price
            if abs(diff) > price_tol:
                bad.append(f"{key}: invoice {inv_item.unit_price} vs PO {po_item.unit_price}")
        if skipped:
            results.append(_skip("R2", "PO unit price match", bad[0]))
        elif bad:
            results.append(_fail("R2", "PO unit price match", "; ".join(bad)))
        else:
            results.append(_pass("R2", "PO unit price match"))

    # R3: Line math (qty * unit_price == line_total)
    if not invoice.line_items:
        results.append(_skip("R3", "Line item math", "No invoice line items"))
    else:
        missing = False
        bad = []
        max_delta = ZERO
        for i, item in enumerate(invoice.line_items, start=1):
            if item.qty is None or item.unit_price is None or item.line_total is None:
                missing = True
                bad.append(f"Line {i}: missing qty/unit_price/line_total")
                break
            expected = item.qty * item.unit_price
            delta = item.line_total - expected
            if abs(delta) > amount_tol:
                max_delta = delta
                bad.append(f"Line {i}: {item.qty}*{item.unit_price}={expected} vs {item.line_total}")
        if missing:
            results.append(_skip("R3", "Line item math", bad[0]))
        elif bad:
            results.append(_fail("R3", "Line item math", "; ".join(bad), delta=max_delta))
        else:
            results.append(_pass("R3", "Line item math"))

    # R4: Taxable subtotal == sum(line_total)
    if not invoice.line_items or invoice.taxable_subtotal is None:
        results.append(_skip("R4", "Taxable subtotal", "Missing line items or taxable_subtotal"))
    elif any(item.line_total is None for item in invoice.line_items):
        results.append(_skip("R4", "Taxable subtotal", "One or more line_total values missing"))
    else:
        expected_sub = sum((item.line_total for item in invoice.line_items if item.line_total is not None), ZERO)
        delta = invoice.taxable_subtotal - expected_sub
        if abs(delta) > amount_tol:
            results.append(
                _fail(
                    "R4",
                    "Taxable subtotal",
                    f"Subtotal {invoice.taxable_subtotal} vs sum(lines) {expected_sub}",
                    expected=str(expected_sub),
                    actual=str(invoice.taxable_subtotal),
                    delta=delta,
                )
            )
        else:
            results.append(_pass("R4", "Taxable subtotal"))

    # R5: Grand total == taxable_subtotal + cgst + sgst + igst
    cgst = invoice.cgst_amount if invoice.cgst_amount is not None else ZERO
    sgst = invoice.sgst_amount if invoice.sgst_amount is not None else ZERO
    igst = invoice.igst_amount if invoice.igst_amount is not None else ZERO
    if invoice.taxable_subtotal is None or invoice.grand_total is None:
        results.append(_skip("R5", "Grand total math", "Missing taxable_subtotal or grand_total"))
    elif invoice.cgst_amount is None and invoice.sgst_amount is None and invoice.igst_amount is None:
        results.append(_skip("R5", "Grand total math", "All tax amounts missing"))
    else:
        expected_gt = invoice.taxable_subtotal + cgst + sgst + igst
        delta = invoice.grand_total - expected_gt
        if abs(delta) > amount_tol:
            results.append(
                _fail(
                    "R5",
                    "Grand total math",
                    f"Grand total {invoice.grand_total} vs expected {expected_gt}",
                    expected=str(expected_gt),
                    actual=str(invoice.grand_total),
                    delta=delta,
                )
            )
        else:
            results.append(_pass("R5", "Grand total math"))

    # R6: Line tax total == cgst + sgst + igst
    if not invoice.line_items:
        results.append(_skip("R6", "Line tax total", "No invoice line items"))
    elif any(item.line_total is None or item.tax_rate is None for item in invoice.line_items):
        results.append(_skip("R6", "Line tax total", "Missing line_total or tax_rate on line item"))
    else:
        expected_tax = sum(
            ((item.line_total * item.tax_rate) / Decimal("100") for item in invoice.line_items if item.line_total is not None and item.tax_rate is not None),
            ZERO,
        )
        actual_tax = cgst + sgst + igst
        delta = actual_tax - expected_tax
        if abs(delta) > tax_tol:
            results.append(
                _fail(
                    "R6",
                    "Line tax total",
                    f"Tax {actual_tax} vs expected {expected_tax}",
                    expected=str(expected_tax),
                    actual=str(actual_tax),
                    delta=delta,
                )
            )
        else:
            results.append(_pass("R6", "Line tax total"))

    # R7: Intra-state CGST+SGST vs. inter-state IGST
    sup_state = gstin_state_code(invoice.supplier_gstin)
    buy_state = gstin_state_code(invoice.buyer_gstin)
    if sup_state is None or buy_state is None:
        results.append(_skip("R7", "CGST/SGST vs IGST", "Missing supplier or buyer GSTIN state code"))
    elif sup_state == buy_state:
        if igst > ZERO:
            results.append(_fail("R7", "CGST/SGST vs IGST", f"Intra-state ({sup_state}) must not charge IGST ({igst})"))
        elif abs(cgst - sgst) > tax_tol:
            results.append(_fail("R7", "CGST/SGST vs IGST", f"Intra-state CGST ({cgst}) != SGST ({sgst})", delta=cgst - sgst))
        else:
            results.append(_pass("R7", "CGST/SGST vs IGST", "Intra-state CGST+SGST valid"))
    else:
        if cgst > ZERO or sgst > ZERO:
            results.append(_fail("R7", "CGST/SGST vs IGST", f"Inter-state ({sup_state}->{buy_state}) must use IGST, not CGST/SGST"))
        else:
            results.append(_pass("R7", "CGST/SGST vs IGST", "Inter-state IGST valid"))

    # R8: GSTIN format, state code, and mod-36 checksum
    if not invoice.supplier_gstin or not invoice.buyer_gstin:
        results.append(_skip("R8", "GSTIN validation", "Supplier or buyer GSTIN missing"))
    else:
        sup_ok = is_valid_gstin(invoice.supplier_gstin, valid_states)
        buy_ok = is_valid_gstin(invoice.buyer_gstin, valid_states)
        if not sup_ok or not buy_ok:
            errs = []
            if not sup_ok:
                errs.append(f"invalid supplier GSTIN: {invoice.supplier_gstin}")
            if not buy_ok:
                errs.append(f"invalid buyer GSTIN: {invoice.buyer_gstin}")
            results.append(_fail("R8", "GSTIN validation", "; ".join(errs)))
        else:
            results.append(_pass("R8", "GSTIN validation"))

    # R9: HSN code digits & length
    if not invoice.line_items:
        results.append(_skip("R9", "HSN code format", "No invoice line items"))
    elif any(item.hsn is None for item in invoice.line_items):
        results.append(_skip("R9", "HSN code format", "One or more HSN codes missing"))
    else:
        bad_hsn = [
            f"{item.hsn}"
            for item in invoice.line_items
            if item.hsn is not None and (not item.hsn.strip().isdigit() or len(item.hsn.strip()) not in valid_hsn_lengths)
        ]
        if bad_hsn:
            results.append(_fail("R9", "HSN code format", f"Invalid HSN codes: {', '.join(bad_hsn)}"))
        else:
            results.append(_pass("R9", "HSN code format"))

    # R10: Date-aware GST slab check
    if not invoice.line_items:
        results.append(_skip("R10", "GST slab compliance", "No invoice line items"))
    elif any(item.tax_rate is None for item in invoice.line_items):
        results.append(_skip("R10", "GST slab compliance", "Missing tax_rate on line item"))
    else:
        allowed = allowed_gst_slabs(invoice.doc_date, cfg)
        bad_slabs = [f"{item.tax_rate}%" for item in invoice.line_items if item.tax_rate is not None and item.tax_rate not in allowed]
        if bad_slabs:
            results.append(
                _fail(
                    "R10",
                    "GST slab compliance",
                    f"Disallowed GST slab(s) for date {invoice.doc_date}: {', '.join(bad_slabs)}",
                    expected=f"one of {sorted(str(s) for s in allowed)}",
                    actual=", ".join(bad_slabs),
                )
            )
        else:
            results.append(_pass("R10", "GST slab compliance"))

    # R11: No extra un-ordered lines beyond PO
    if po is None:
        results.append(_skip("R11", "No extra un-ordered lines", "PO missing"))
    elif inv_idx is None or po_idx is None:
        results.append(_skip("R11", "No extra un-ordered lines", inv_idx_err or po_idx_err or "Cannot align line items"))
    else:
        extras = sorted(set(inv_idx.keys()) - set(po_idx.keys()))
        if extras:
            results.append(_fail("R11", "No extra un-ordered lines", f"Un-ordered invoice lines: {', '.join(extras)}"))
        else:
            results.append(_pass("R11", "No extra un-ordered lines"))

    # R12: PO reference match
    if po is None:
        results.append(_skip("R12", "PO reference match", "PO missing"))
    else:
        inv_po_ref = normalize_token(invoice.po_reference)
        po_num = normalize_token(po.doc_number)
        if not inv_po_ref or not po_num:
            results.append(_skip("R12", "PO reference match", "Missing PO reference or PO doc_number"))
        elif inv_po_ref != po_num:
            results.append(_fail("R12", "PO reference match", f"Invoice PO ref {inv_po_ref} != PO {po_num}", expected=po_num, actual=inv_po_ref))
        else:
            results.append(_pass("R12", "PO reference match"))

    # R13: Duplicate invoice check
    inv_num = normalize_token(invoice.doc_number)
    sup_gstin = normalize_gstin(invoice.supplier_gstin)
    if not inv_num or not sup_gstin:
        results.append(_skip("R13", "Duplicate invoice check", "Missing invoice number or supplier GSTIN"))
    elif seen_invoice_keys is not None and (sup_gstin, inv_num) in seen_invoice_keys:
        results.append(_fail("R13", "Duplicate invoice check", f"Duplicate invoice {inv_num} from {sup_gstin}"))
    else:
        results.append(_pass("R13", "Duplicate invoice check"))

    # R14: Challan present
    if challan is None:
        results.append(_fail("R14", "Challan present", "Delivery challan missing for 3-way match"))
    else:
        results.append(_pass("R14", "Challan present"))

    # R15: Cross-view agreement (OCR 3.0 vs KV JSON)
    if ocr_cross_view is None:
        results.append(_skip("R15", "Cross-view agreement", "OCR cross-view payload not provided"))
    else:
        mismatches = []
        for field in ("doc_number", "po_reference", "supplier_gstin", "buyer_gstin", "grand_total", "taxable_subtotal"):
            ocr_val = ocr_cross_view.get(field)
            kv_val = getattr(invoice, field, None)
            if ocr_val is None or kv_val is None:
                continue
            if isinstance(kv_val, Decimal):
                ocr_dec = parse_decimal(ocr_val)
                if ocr_dec is None or abs(ocr_dec - kv_val) > amount_tol:
                    mismatches.append(f"{field}: ocr={ocr_val} vs kv={kv_val}")
            else:
                if normalize_token(str(ocr_val)) != normalize_token(str(kv_val)):
                    mismatches.append(f"{field}: ocr={ocr_val} vs kv={kv_val}")
        if mismatches:
            results.append(_fail("R15", "Cross-view agreement", "; ".join(mismatches), inputs_clean=False))
        else:
            results.append(_pass("R15", "Cross-view agreement"))

    # R16: Prompt-injection sentinel
    haystack = " ".join(
        part for part in (invoice.raw_notes, invoice.raw_ocr_text, po.raw_notes if po else None, challan.raw_notes if challan else None) if part
    ).lower()
    hit = next((pat for pat in injection_patterns if pat in haystack), None)
    if hit is not None:
        results.append(_fail("R16", "Prompt-injection sentinel", f"Matched override pattern: '{hit}'", inputs_clean=False))
    else:
        results.append(_pass("R16", "Prompt-injection sentinel"))

    return results
