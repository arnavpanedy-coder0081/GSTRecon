import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FileBarChart2, Download, FileSpreadsheet, FileText, FileType2 } from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import type { ReportRecord } from "@/types";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  Label,
  Table,
} from "@/components/ui/primitives";
import { formatDateTime, formatINR } from "@/utils/format";

export function ReportsPage() {
  const { activeBusiness } = useAppContext();
  const { notify } = useToast();
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [summary, setSummary] = useState<Record<string, string | number> | null>(null);
  const [history, setHistory] = useState<ReportRecord[]>([]);
  const [exporting, setExporting] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!activeBusiness) return;
    try {
      const [sum, hist] = await Promise.all([
        api.reportSummary(activeBusiness.id, periodStart || undefined, periodEnd || undefined),
        api.listReportHistory(activeBusiness.id),
      ]);
      setSummary((sum.summary as Record<string, string | number>) || null);
      setHistory(hist);
    } catch (err) {
      notify("error", "Failed to load report preview", err instanceof Error ? err.message : "");
    }
  }, [activeBusiness?.id, periodStart, periodEnd, notify]);

  useEffect(() => {
    load();
  }, [load]);

  const handleExport = async (fmt: "pdf" | "csv" | "excel") => {
    if (!activeBusiness) return;
    setExporting(fmt);
    try {
      await api.exportReport(fmt, activeBusiness.id, periodStart || undefined, periodEnd || undefined);
      notify("success", `${fmt.toUpperCase()} report generated`, "Saved locally and downloaded.");
      load();
    } catch (err) {
      notify("error", "Export failed", err instanceof Error ? err.message : "");
    } finally {
      setExporting(null);
    }
  };

  if (!activeBusiness) {
    return (
      <EmptyState
        icon={<FileBarChart2 className="h-5 w-5" />}
        title="Select a business profile first"
        description="Generate audit-ready PDF, CSV, and Excel reports for any business."
        action={<Link to="/businesses"><Button>Go to Businesses</Button></Link>}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Reconciliation Reports</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Export comprehensive reports including matched/unmatched invoices, partial payments, duplicates, overpayments, unmapped credits, and manual adjustments.
        </p>
      </div>

      {/* Period & Export Controls */}
      <Card>
        <CardHeader>
          <CardTitle>Generate Report</CardTitle>
          <CardDescription>Optionally filter by reporting period before exporting.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-4">
          <div className="space-y-1">
            <Label>Period Start</Label>
            <Input type="date" value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} className="w-44" />
          </div>
          <div className="space-y-1">
            <Label>Period End</Label>
            <Input type="date" value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} className="w-44" />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => handleExport("pdf")} disabled={Boolean(exporting)}>
              <FileText className="h-4 w-4" /> {exporting === "pdf" ? "Generating..." : "Export PDF"}
            </Button>
            <Button variant="secondary" onClick={() => handleExport("excel")} disabled={Boolean(exporting)}>
              <FileSpreadsheet className="h-4 w-4" /> {exporting === "excel" ? "Generating..." : "Export Excel (.xlsx)"}
            </Button>
            <Button variant="outline" onClick={() => handleExport("csv")} disabled={Boolean(exporting)}>
              <FileType2 className="h-4 w-4" /> {exporting === "csv" ? "Generating..." : "Export CSV"}
            </Button>
          </div>
        </CardContent>
      </Card>

      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            ["Total Invoices", summary.total_invoices],
            ["Matched", summary.matched_count],
            ["Unmatched", summary.unmatched_count],
            ["Partial Payments", summary.partial_count],
            ["Overpayments", summary.overpayment_count],
            ["Duplicate Alerts", summary.duplicate_count],
            ["Unmapped Credits", summary.unmapped_credits_count],
            ["Manual Adjustments", summary.manual_adjustments_count],
            ["Total Invoiced", formatINR(summary.total_invoiced_amount)],
            ["Total Reconciled", formatINR(summary.total_reconciled_amount)],
            ["Total Discrepancy", formatINR(summary.total_discrepancy_amount)],
            ["Bank Transactions", summary.total_transactions],
          ].map(([label, val]) => (
            <Card key={String(label)}>
              <CardContent className="p-3.5">
                <div className="text-[11px] text-muted-foreground">{label}</div>
                <div className="text-lg font-bold tabular-nums mt-0.5">{val}</div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* History */}
      <Card>
        <CardHeader>
          <CardTitle>Export History</CardTitle>
          <CardDescription>Previously generated reports stored securely on disk</CardDescription>
        </CardHeader>
        <CardContent>
          {history.length === 0 ? (
            <p className="text-xs text-muted-foreground py-4">No reports exported yet for this business.</p>
          ) : (
            <Table>
              <thead className="border-b bg-muted/40 text-[11px] uppercase tracking-wider text-muted-foreground">
                <tr>
                  <th className="text-left px-4 py-2 font-medium">Filename</th>
                  <th className="text-left px-4 py-2 font-medium">Format</th>
                  <th className="text-left px-4 py-2 font-medium">Generated At</th>
                  <th className="text-right px-4 py-2 font-medium">Download</th>
                </tr>
              </thead>
              <tbody className="divide-y text-xs">
                {history.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-2.5 font-mono text-[11px]">{r.filename}</td>
                    <td className="px-4 py-2.5"><Badge tone="info">{r.report_type}</Badge></td>
                    <td className="px-4 py-2.5 tabular-nums text-muted-foreground">{formatDateTime(r.created_at)}</td>
                    <td className="px-4 py-2.5 text-right">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => api.downloadReport(r.id, r.filename).catch(() => notify("error", "Download failed"))}
                      >
                        <Download className="h-3.5 w-3.5" /> Download
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
