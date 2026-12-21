"""CSV reconciliation report exporter."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


def export_csv_report(data: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(["GSTRecon Reconciliation Report"])
        writer.writerow(["Business", data["business"]["name"]])
        writer.writerow(["GSTIN", data["business"]["gstin"]])
        writer.writerow(["Reporting Period", data["period_label"]])
        writer.writerow(["Generated At", data["generated_at"]])
        writer.writerow([])

        writer.writerow(["=== RECONCILIATION SUMMARY ==="])
        for k, v in data["summary"].items():
            writer.writerow([k.replace("_", " ").title(), v])
        writer.writerow([])

        sections = [
            ("MATCHED INVOICES", data["matched_invoices"]),
            ("UNMATCHED INVOICES", data["unmatched_invoices"]),
            ("PARTIAL PAYMENTS", data["partial_payments"]),
            ("OVERPAYMENTS", data["overpayments"]),
            ("DUPLICATE TRANSACTIONS", data["duplicate_transactions"]),
            ("UNMAPPED BANK CREDITS", data["unmapped_credits"]),
            ("MANUAL ADJUSTMENTS", data["manual_adjustments"]),
            ("DISCREPANCIES", data["discrepancies"]),
        ]

        for title, rows in sections:
            writer.writerow([f"=== {title} ==="])
            if not rows:
                writer.writerow(["No records."])
            else:
                headers = list(rows[0].keys())
                writer.writerow([h.replace("_", " ").title() for h in headers])
                for r in rows:
                    writer.writerow([r.get(h, "") for h in headers])
            writer.writerow([])

    return output_path
