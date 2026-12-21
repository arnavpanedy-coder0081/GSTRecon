"""Styled ReportLab PDF reconciliation report exporter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PRIMARY = colors.HexColor("#0F172A")
ACCENT = colors.HexColor("#2563EB")
LIGHT_BG = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#CBD5E1")


def _truncate(val: Any, max_len: int = 40) -> str:
    s = str(val or "")
    return s if len(s) <= max_len else s[: max_len - 3] + "..."


def _build_section_table(title: str, rows: list[dict[str, Any]], columns: list[tuple[str, str]], styles) -> list:
    elements = [Spacer(1, 5 * mm), Paragraph(title, styles["SectionHeading"])]
    if not rows:
        elements.append(Paragraph("No records in this section.", styles["BodySmall"]))
        return elements

    header = [label for _, label in columns]
    table_data = [header]
    for r in rows[:200]:
        table_data.append([_truncate(r.get(key, ""), 34) for key, _ in columns])

    tbl = Table(table_data, repeatRows=1)
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("FONTSIZE", (0, 1), (-1, -1), 7.5),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
            ("GRID", (0, 0), (-1, -1), 0.3, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    elements.append(tbl)
    if len(rows) > 200:
        elements.append(Paragraph(f"Showing first 200 of {len(rows)} records. Export CSV/XLSX for full list.", styles["BodySmall"]))
    return elements


def export_pdf_report(data: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title="GSTRecon Reconciliation Report",
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("ReportTitle", parent=styles["Heading1"], textColor=PRIMARY, fontSize=18, spaceAfter=2))
    styles.add(ParagraphStyle("ReportSub", parent=styles["Normal"], textColor=colors.HexColor("#475569"), fontSize=9, spaceAfter=8))
    styles.add(ParagraphStyle("SectionHeading", parent=styles["Heading2"], textColor=ACCENT, fontSize=11, spaceBefore=6, spaceAfter=4))
    styles.add(ParagraphStyle("BodySmall", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#334155")))

    story: list = []
    biz = data["business"]
    summary = data["summary"]

    story.append(Paragraph("GSTRecon — Invoice & GST Reconciliation Report", styles["ReportTitle"]))
    story.append(
        Paragraph(
            f"<b>Business:</b> {biz['name']} &nbsp;|&nbsp; <b>GSTIN:</b> {biz['gstin']} &nbsp;|&nbsp; "
            f"<b>Period:</b> {data['period_label']} &nbsp;|&nbsp; <b>Generated:</b> {data['generated_at']}",
            styles["ReportSub"],
        )
    )

    # Summary KPI table
    kpi_rows = [
        ["Total Invoices", str(summary["total_invoices"]), "Matched Invoices", str(summary["matched_count"]), "Total Invoiced (INR)", summary["total_invoiced_amount"]],
        ["Total Transactions", str(summary["total_transactions"]), "Unmatched Invoices", str(summary["unmatched_count"]), "Total Reconciled (INR)", summary["total_reconciled_amount"]],
        ["Partial Payments", str(summary["partial_count"]), "Duplicate Alerts", str(summary["duplicate_count"]), "Discrepancy Amt (INR)", summary["total_discrepancy_amount"]],
        ["Overpayments", str(summary["overpayment_count"]), "Unmapped Credits", str(summary["unmapped_credits_count"]), "Manual Adjustments", str(summary["manual_adjustments_count"])],
    ]
    kpi_table = Table(kpi_rows, colWidths=[40 * mm, 28 * mm, 42 * mm, 28 * mm, 48 * mm, 42 * mm])
    kpi_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
            ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
            ("BACKGROUND", (4, 0), (4, -1), colors.HexColor("#EEF2FF")),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
            ("FONTNAME", (4, 0), (4, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.append(Paragraph("1. Reconciliation Summary", styles["SectionHeading"]))
    story.append(kpi_table)

    story.extend(
        _build_section_table(
            "2. Successfully Matched Invoices",
            data["matched_invoices"],
            [
                ("invoice_number", "Invoice #"),
                ("invoice_date", "Inv Date"),
                ("party_name", "Party"),
                ("invoice_amount", "Inv Amt (INR)"),
                ("transaction_date", "Txn Date"),
                ("reference_number", "Ref #"),
                ("matched_amount", "Matched (INR)"),
                ("confidence_score", "Score"),
            ],
            styles,
        )
    )
    story.extend(
        _build_section_table(
            "3. Unmatched Invoices",
            data["unmatched_invoices"],
            [
                ("invoice_number", "Invoice #"),
                ("invoice_date", "Date"),
                ("buyer_name", "Buyer"),
                ("gstin", "GSTIN"),
                ("total_amount", "Total (INR)"),
                ("remaining_amount", "Remaining (INR)"),
                ("status", "Status"),
            ],
            styles,
        )
    )
    story.extend(
        _build_section_table(
            "4. Partial Payments",
            data["partial_payments"],
            [
                ("invoice_number", "Invoice #"),
                ("invoice_amount", "Inv Amt (INR)"),
                ("matched_amount", "Paid (INR)"),
                ("remaining_amount", "Remaining (INR)"),
                ("transaction_date", "Txn Date"),
                ("reference_number", "Ref #"),
                ("review_status", "Review"),
            ],
            styles,
        )
    )
    story.extend(
        _build_section_table(
            "5. Duplicate Transactions & Repeated Payment Alerts",
            data["duplicate_transactions"],
            [
                ("date", "Date"),
                ("reference_number", "Ref #"),
                ("description", "Description"),
                ("credit_amount", "Credit (INR)"),
                ("reason", "Reason"),
            ],
            styles,
        )
    )
    story.extend(
        _build_section_table(
            "6. Unmapped Bank Credits",
            data["unmapped_credits"],
            [
                ("date", "Date"),
                ("reference_number", "Ref #"),
                ("description", "Description"),
                ("credit_amount", "Credit (INR)"),
            ],
            styles,
        )
    )
    story.extend(
        _build_section_table(
            "7. Overpayments",
            data["overpayments"],
            [
                ("invoice_number", "Invoice #"),
                ("invoice_amount", "Inv Amt (INR)"),
                ("matched_amount", "Credit (INR)"),
                ("transaction_date", "Txn Date"),
                ("reference_number", "Ref #"),
                ("review_status", "Review"),
            ],
            styles,
        )
    )
    story.extend(
        _build_section_table(
            "8. Manual Adjustments",
            data["manual_adjustments"],
            [
                ("invoice_number", "Invoice #"),
                ("reference_number", "Ref #"),
                ("matched_amount", "Allocated (INR)"),
                ("matching_method", "Method"),
                ("review_status", "Review"),
                ("notes", "Notes"),
            ],
            styles,
        )
    )

    doc.build(story)
    return output_path
