"""Formatted multi-sheet Excel (XLSX) reconciliation report exporter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10)
TITLE_FONT = Font(color="0F172A", bold=True, size=14)
SUB_FONT = Font(color="475569", size=10)
ACCENT_FILL = PatternFill(start_color="EEF2FF", end_color="EEF2FF", fill_type="solid")


def _write_table_sheet(wb: Workbook, title: str, rows: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(title=title[:31])
    if not rows:
        ws.append([f"No records for {title}."])
        ws["A1"].font = SUB_FONT
        return

    headers = list(rows[0].keys())
    display_headers = [h.replace("_", " ").title() for h in headers]
    ws.append(display_headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for r in rows:
        ws.append([r.get(h, "") for h in headers])

    for col_idx in range(1, len(headers) + 1):
        max_len = len(display_headers[col_idx - 1])
        for row_idx in range(2, min(ws.max_row + 1, 200)):
            val = str(ws.cell(row=row_idx, column=col_idx).value or "")
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 48)
    ws.freeze_panes = "A2"


def export_excel_report(data: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"

    ws["A1"] = "GSTRecon — Invoice & GST Reconciliation Report"
    ws["A1"].font = TITLE_FONT
    ws.append([])
    ws.append(["Business Name", data["business"]["name"]])
    ws.append(["GSTIN", data["business"]["gstin"]])
    ws.append(["Reporting Period", data["period_label"]])
    ws.append(["Generated At", data["generated_at"]])
    ws.append([])

    ws.append(["Metric", "Value"])
    metric_header_row = ws.max_row
    for col_idx in (1, 2):
        c = ws.cell(row=metric_header_row, column=col_idx)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT

    summary = data["summary"]
    metrics = [
        ("Total Invoices", summary["total_invoices"]),
        ("Total Transactions", summary["total_transactions"]),
        ("Matched Invoices", summary["matched_count"]),
        ("Unmatched Invoices", summary["unmatched_count"]),
        ("Partial Payments", summary["partial_count"]),
        ("Overpayments", summary["overpayment_count"]),
        ("Duplicate Alerts", summary["duplicate_count"]),
        ("Unmapped Bank Credits", summary["unmapped_credits_count"]),
        ("Manual Adjustments", summary["manual_adjustments_count"]),
        ("Total Invoiced Amount (INR)", summary["total_invoiced_amount"]),
        ("Total Reconciled Amount (INR)", summary["total_reconciled_amount"]),
        ("Total Discrepancy Amount (INR)", summary["total_discrepancy_amount"]),
    ]
    for label, val in metrics:
        ws.append([label, val])
        row_idx = ws.max_row
        if "INR" in label:
            ws.cell(row=row_idx, column=1).fill = ACCENT_FILL
            ws.cell(row=row_idx, column=2).fill = ACCENT_FILL
            ws.cell(row=row_idx, column=2).font = Font(bold=True)

    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 28

    _write_table_sheet(wb, "Matched Invoices", data["matched_invoices"])
    _write_table_sheet(wb, "Unmatched Invoices", data["unmatched_invoices"])
    _write_table_sheet(wb, "Partial Payments", data["partial_payments"])
    _write_table_sheet(wb, "Overpayments", data["overpayments"])
    _write_table_sheet(wb, "Duplicate Transactions", data["duplicate_transactions"])
    _write_table_sheet(wb, "Unmapped Credits", data["unmapped_credits"])
    _write_table_sheet(wb, "Manual Adjustments", data["manual_adjustments"])
    _write_table_sheet(wb, "Discrepancies", data["discrepancies"])

    wb.save(str(output_path))
    return output_path
