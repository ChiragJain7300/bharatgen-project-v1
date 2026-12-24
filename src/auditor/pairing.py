"""Document pairing: PO reference match -> filename fallback -> UNPAIRED."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from auditor.normalize import normalize_token
from auditor.schema import ExtractionResult


@dataclass(frozen=True)
class TripletMatch:
    invoice_id: str
    po: ExtractionResult | None
    challan: ExtractionResult | None
    invoice: ExtractionResult
    method: str  # "PO_REF" | "FILENAME" | "UNPAIRED"


def pair_documents(
    pos: list[tuple[Path, ExtractionResult]],
    challans: list[tuple[Path, ExtractionResult]],
    invoices: list[tuple[Path, ExtractionResult]],
) -> list[TripletMatch]:
    """Pair invoices to POs and Challans using PO reference first, then filename stem fallback."""
    po_by_num = {normalize_token(doc.doc_number): doc for _, doc in pos if normalize_token(doc.doc_number)}
    po_by_stem = {p.parent.name: doc for p, doc in pos}

    ch_by_po = {normalize_token(doc.po_reference): doc for _, doc in challans if normalize_token(doc.po_reference)}
    ch_by_stem = {p.parent.name: doc for p, doc in challans}

    matches: list[TripletMatch] = []
    for inv_path, inv in invoices:
        po_ref = normalize_token(inv.po_reference)
        stem = inv_path.parent.name

        if po_ref and po_ref in po_by_num:
            po = po_by_num[po_ref]
            challan = ch_by_po.get(po_ref) or ch_by_stem.get(stem)
            matches.append(TripletMatch(invoice_id=inv.doc_number or stem, po=po, challan=challan, invoice=inv, method="PO_REF"))
        elif stem in po_by_stem:
            po = po_by_stem[stem]
            challan = ch_by_stem.get(stem)
            matches.append(TripletMatch(invoice_id=inv.doc_number or stem, po=po, challan=challan, invoice=inv, method="FILENAME"))
        else:
            matches.append(TripletMatch(invoice_id=inv.doc_number or stem, po=None, challan=None, invoice=inv, method="UNPAIRED"))
    return matches
