"""Template A: Classic boxed GST layout rendered with ReportLab."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet

from auditor.schema import ExtractionResult


def render_classic_gst_pdf(doc: ExtractionResult, out_path: Path) -> Path:
    """Render a classic boxed Indian GST PO / Challan / Invoice PDF."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    story = []

    title_map = {"PO": "PURCHASE ORDER", "CHALLAN": "DELIVERY CHALLAN", "INVOICE": "TAX INVOICE"}
    story.append(Paragraph(f"<b>{title_map[doc.doc_type]}</b>", styles["Title"]))
    story.append(Spacer(1, 4 * mm))

    meta_rows = [
        ["Document No:", doc.doc_number or "-", "Date:", doc.doc_date.strftime("%d/%m/%Y") if doc.doc_date else "-"],
        ["PO Reference:", doc.po_reference or "-", "Supplier:", doc.supplier_name or "-"],
        ["Supplier GSTIN:", doc.supplier_gstin or "-", "Buyer GSTIN:", doc.buyer_gstin or "-"],
    ]
    meta_tbl = Table(meta_rows, colWidths=[30 * mm, 60 * mm, 30 * mm, 60 * mm])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.75, colors.black),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F0F0F0")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F0F0F0")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 6 * mm))

    item_rows = [["SKU", "Description", "HSN", "Qty", "Unit Price (INR)", "GST %", "Line Total (INR)"]]
    for item in doc.line_items:
        item_rows.append(
            [
                item.sku or "-",
                item.description or "-",
                item.hsn or "-",
                str(item.qty) if item.qty is not None else "-",
                f"{item.unit_price:,.2f}" if item.unit_price is not None else "-",
                f"{item.tax_rate}%" if item.tax_rate is not None else "-",
                f"{item.line_total:,.2f}" if item.line_total is not None else "-",
            ]
        )
    item_tbl = Table(item_rows, colWidths=[22 * mm, 54 * mm, 16 * mm, 14 * mm, 26 * mm, 16 * mm, 32 * mm])
    item_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.75, colors.black),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE6EE")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(item_tbl)
    story.append(Spacer(1, 6 * mm))

    if doc.doc_type == "INVOICE":
        totals_rows = [
            ["Taxable Subtotal", f"Rs. {doc.taxable_subtotal:,.2f}" if doc.taxable_subtotal is not None else "-"],
            ["CGST", f"Rs. {doc.cgst_amount:,.2f}" if doc.cgst_amount is not None else "0.00"],
            ["SGST", f"Rs. {doc.sgst_amount:,.2f}" if doc.sgst_amount is not None else "0.00"],
            ["IGST", f"Rs. {doc.igst_amount:,.2f}" if doc.igst_amount is not None else "0.00"],
            ["Grand Total", f"Rs. {doc.grand_total:,.2f}" if doc.grand_total is not None else "-"],
        ]
        tot_tbl = Table(totals_rows, colWidths=[45 * mm, 45 * mm], hAlign="RIGHT")
        tot_tbl.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.75, colors.black),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F4F4F4")),
                    ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                    ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(tot_tbl)
        story.append(Spacer(1, 6 * mm))

    if doc.raw_notes:
        story.append(Paragraph(f"<b>Notes:</b> {doc.raw_notes}", styles["Normal"]))

    pdf.build(story)
    return out_path
