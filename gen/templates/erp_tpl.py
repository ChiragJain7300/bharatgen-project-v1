"""Template B: Modern minimal ERP/SaaS layout rendered with ReportLab."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from auditor.schema import ExtractionResult

_ACCENT = colors.HexColor("#1E3A5F")
_MUTED = colors.HexColor("#64748B")
_ROW_BG = colors.HexColor("#F8FAFC")


def render_erp_pdf(doc: ExtractionResult, out_path: Path) -> Path:
    """Render a clean modern ERP/SaaS layout PDF (ReportLab fallback for WeasyPrint)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    styles = getSampleStyleSheet()
    story = []

    header = Table(
        [
            [
                Paragraph(f"<font color='#1E3A5F' size='16'><b>{doc.supplier_name or 'ACME SUPPLIES PVT LTD'}</b></font>", styles["Normal"]),
                Paragraph(f"<font color='#64748B' size='11'><b>{doc.doc_type}</b></font><br/>{doc.doc_number or '-'}", styles["Normal"]),
            ]
        ],
        colWidths=[115 * mm, 63 * mm],
    )
    header.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    story.append(header)
    story.append(Spacer(1, 3 * mm))
    story.append(HRFlowable(width="100%", thickness=1.5, color=_ACCENT))
    story.append(Spacer(1, 5 * mm))

    info = Table(
        [
            ["Date", "PO Ref", "Supplier GSTIN", "Buyer GSTIN"],
            [
                doc.doc_date.strftime("%d/%m/%Y") if doc.doc_date else "-",
                doc.po_reference or "-",
                doc.supplier_gstin or "-",
                doc.buyer_gstin or "-",
            ],
        ],
        colWidths=[30 * mm, 38 * mm, 55 * mm, 55 * mm],
    )
    info.setStyle(
        TableStyle(
            [
                ("TEXTCOLOR", (0, 0), (-1, 0), _MUTED),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.5),
                ("FONTSIZE", (0, 1), (-1, 1), 8.5),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
            ]
        )
    )
    story.append(info)
    story.append(Spacer(1, 7 * mm))

    rows = [["ITEM / SKU", "HSN", "QTY", "RATE", "GST", "AMOUNT"]]
    for item in doc.line_items:
        rows.append(
            [
                f"{item.description or '-'} ({item.sku or '-'})",
                item.hsn or "-",
                str(item.qty) if item.qty is not None else "-",
                f"{item.unit_price:,.2f}" if item.unit_price is not None else "-",
                f"{item.tax_rate}%" if item.tax_rate is not None else "-",
                f"{item.line_total:,.2f}" if item.line_total is not None else "-",
            ]
        )
    tbl = Table(rows, colWidths=[72 * mm, 20 * mm, 16 * mm, 24 * mm, 16 * mm, 30 * mm])
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), _ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]
    for idx in range(2, len(rows), 2):
        style_cmds.append(("BACKGROUND", (0, idx), (-1, idx), _ROW_BG))
    tbl.setStyle(TableStyle(style_cmds))
    story.append(tbl)
    story.append(Spacer(1, 6 * mm))

    if doc.doc_type == "INVOICE":
        tot = Table(
            [
                ["Subtotal", f"INR {doc.taxable_subtotal:,.2f}" if doc.taxable_subtotal is not None else "-"],
                ["CGST / SGST", f"INR {(doc.cgst_amount or 0):,.2f} / {(doc.sgst_amount or 0):,.2f}"],
                ["IGST", f"INR {(doc.igst_amount or 0):,.2f}"],
                ["Total Due", f"INR {doc.grand_total:,.2f}" if doc.grand_total is not None else "-"],
            ],
            colWidths=[40 * mm, 50 * mm],
            hAlign="RIGHT",
        )
        tot.setStyle(
            TableStyle(
                [
                    ("LINEABOVE", (0, -1), (-1, -1), 1.2, _ACCENT),
                    ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                    ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(tot)
        story.append(Spacer(1, 6 * mm))

    if doc.raw_notes:
        story.append(Paragraph(f"<font color='#475569'><i>{doc.raw_notes}</i></font>", styles["Normal"]))

    pdf.build(story)
    return out_path
