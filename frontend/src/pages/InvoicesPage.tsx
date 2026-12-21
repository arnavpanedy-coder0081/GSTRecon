import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { FileText, Upload, Search, Eye, Trash2, RefreshCw, AlertTriangle } from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import type { Invoice } from "@/types";
import {
  Badge,
  Button,
  Card,
  CardContent,
  EmptyState,
  Input,
  Select,
  StatusBadge,
  Table,
} from "@/components/ui/primitives";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { formatDateDDMMYYYY, formatINR } from "@/utils/format";

export function InvoicesPage() {
  const { activeBusiness, refreshBusinesses, refreshJobs } = useAppContext();
  const { notify } = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [search, setSearch] = useState("");
  const [reconFilter, setReconFilter] = useState("ALL");
  const [extractFilter, setExtractFilter] = useState("ALL");
  const [category, setCategory] = useState("Sales");
  const [deleteTarget, setDeleteTarget] = useState<Invoice | null>(null);

  const load = useCallback(async () => {
    if (!activeBusiness) return;
    setLoading(true);
    try {
      const data = await api.listInvoices(activeBusiness.id, {
        search: search || undefined,
        status: reconFilter,
        extraction_status: extractFilter,
      });
      setInvoices(data);
    } catch (err) {
      notify("error", "Failed to load invoices", err instanceof Error ? err.message : "");
    } finally {
      setLoading(false);
    }
  }, [activeBusiness?.id, search, reconFilter, extractFilter, notify]);

  useEffect(() => {
    load();
  }, [load]);

  const handleFiles = async (fileList: FileList | File[]) => {
    if (!activeBusiness) return;
    const files = Array.from(fileList).filter((f) => f.name.toLowerCase().endsWith(".pdf"));
    if (files.length === 0) {
      notify("error", "No PDF files selected", "Please upload digitally generated or scanned .pdf invoices.");
      return;
    }
    setUploading(true);
    try {
      const res = await api.uploadInvoices(activeBusiness.id, files, category);
      notify(
        "success",
        "Invoices uploaded",
        `${res.accepted} queued for extraction${res.duplicates ? `, ${res.duplicates} duplicate(s) skipped` : ""}${res.errors ? `, ${res.errors} failed` : ""}.`,
      );
      await refreshJobs();
      await refreshBusinesses();
      window.setTimeout(load, 800);
      window.setTimeout(load, 2200);
    } catch (err) {
      notify("error", "Upload failed", err instanceof Error ? err.message : "");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteInvoice(deleteTarget.id);
      notify("success", "Invoice deleted", deleteTarget.invoice_number || deleteTarget.original_filename);
      setDeleteTarget(null);
      await load();
      await refreshBusinesses();
    } catch (err) {
      notify("error", "Delete failed", err instanceof Error ? err.message : "");
    }
  };

  if (!activeBusiness) {
    return (
      <EmptyState
        icon={<FileText className="h-5 w-5" />}
        title="Select or create a business first"
        description="Invoices belong to an active business profile to keep financial records strictly separated."
        action={
          <Link to="/businesses">
            <Button>Go to Businesses</Button>
          </Link>
        }
      />
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Invoices</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Upload single or bulk PDF invoices. Digital text and scanned documents (via Tesseract OCR) are extracted automatically.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={load} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
          <Select value={category} onChange={(e) => setCategory(e.target.value)} className="w-32 h-8 text-xs">
            <option value="Sales">Sales</option>
            <option value="Purchase">Purchase</option>
            <option value="Service">Service</option>
            <option value="Expense">Expense</option>
          </Select>
          <Button size="sm" onClick={() => fileInputRef.current?.click()} disabled={uploading}>
            <Upload className="h-3.5 w-3.5" /> {uploading ? "Uploading..." : "Upload PDFs"}
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            multiple
            className="hidden"
            onChange={(e) => e.target.files && handleFiles(e.target.files)}
          />
        </div>
      </div>

      {/* Drag and drop zone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          if (e.dataTransfer.files?.length) handleFiles(e.dataTransfer.files);
        }}
        onClick={() => fileInputRef.current?.click()}
        className={`cursor-pointer rounded-lg border-2 border-dashed p-5 text-center transition-colors ${
          dragOver ? "border-primary bg-primary/5" : "border-border hover:border-primary/50 bg-card"
        }`}
      >
        <Upload className="h-5 w-5 mx-auto text-muted-foreground mb-1.5" />
        <div className="text-xs font-medium text-foreground">
          Drag and drop one or multiple PDF invoices here, or click to browse
        </div>
        <div className="text-[11px] text-muted-foreground mt-0.5">
          Max 25 MB per PDF · Up to 100 files per batch · Duplicates detected automatically by SHA-256 hash
        </div>
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="p-3 flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search invoice #, buyer, seller, GSTIN..."
              className="pl-8 h-8 text-xs"
            />
          </div>
          <Select value={reconFilter} onChange={(e) => setReconFilter(e.target.value)} className="w-44 h-8 text-xs">
            <option value="ALL">All Recon Statuses</option>
            <option value="MATCHED">Matched</option>
            <option value="PENDING_REVIEW">Pending Review</option>
            <option value="PARTIAL_PAYMENT">Partial Payment</option>
            <option value="PARTIAL_CANDIDATE">Partial Candidate</option>
            <option value="OVERPAID">Overpaid</option>
            <option value="UNMATCHED">Unmatched</option>
          </Select>
          <Select value={extractFilter} onChange={(e) => setExtractFilter(e.target.value)} className="w-44 h-8 text-xs">
            <option value="ALL">All Extraction States</option>
            <option value="EXTRACTED">Extracted</option>
            <option value="VERIFIED">Verified</option>
            <option value="NEEDS_MANUAL_REVIEW">Needs Manual Review</option>
            <option value="PENDING">Pending</option>
            <option value="FAILED">Failed</option>
          </Select>
        </CardContent>
      </Card>

      {invoices.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-5 w-5" />}
          title="No invoices found"
          description="Upload PDF invoices above or adjust your search filters."
        />
      ) : (
        <Card>
          <Table>
            <thead className="border-b bg-muted/40 text-[11px] uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="text-left px-4 py-2.5 font-medium">Invoice #</th>
                <th className="text-left px-4 py-2.5 font-medium">Date</th>
                <th className="text-left px-4 py-2.5 font-medium">Buyer / Seller</th>
                <th className="text-right px-4 py-2.5 font-medium">Taxable</th>
                <th className="text-right px-4 py-2.5 font-medium">GST</th>
                <th className="text-right px-4 py-2.5 font-medium">Total</th>
                <th className="text-left px-4 py-2.5 font-medium">Extraction</th>
                <th className="text-left px-4 py-2.5 font-medium">Recon Status</th>
                <th className="text-right px-4 py-2.5 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y text-xs">
              {invoices.map((inv) => {
                const gstTotal =
                  Number(inv.cgst_amount) + Number(inv.sgst_amount) + Number(inv.igst_amount);
                return (
                  <tr key={inv.id} className="hover:bg-muted/30 transition-colors">
                    <td className="px-4 py-3">
                      <div className="font-medium text-foreground flex items-center gap-1.5">
                        <Link to={`/invoices/${inv.id}`} className="hover:underline text-primary">
                          {inv.invoice_number || "Pending / Unread"}
                        </Link>
                        {inv.is_duplicate_number && (
                          <span title="Duplicate invoice number">
                            <AlertTriangle className="h-3.5 w-3.5 text-red-500" />
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-muted-foreground truncate max-w-[180px]">
                        {inv.original_filename}
                      </div>
                    </td>
                    <td className="px-4 py-3 tabular-nums whitespace-nowrap">
                      {formatDateDDMMYYYY(inv.invoice_date)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="truncate max-w-[200px] font-medium">
                        {inv.buyer_name || inv.seller_name || "—"}
                      </div>
                      <div className="text-[11px] font-mono text-muted-foreground">
                        {inv.buyer_gstin || inv.seller_gstin || ""}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">{formatINR(inv.taxable_amount)}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-muted-foreground">
                      {formatINR(gstTotal)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums font-semibold">
                      {formatINR(inv.total_amount)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-col gap-0.5">
                        <StatusBadge status={inv.extraction_status} />
                        <span className="text-[10px] text-muted-foreground">
                          {inv.extraction_confidence.toFixed(0)}% conf
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inv.reconciliation_status} />
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <Link to={`/invoices/${inv.id}`}>
                        <Button size="icon" variant="ghost" aria-label="View invoice">
                          <Eye className="h-3.5 w-3.5" />
                        </Button>
                      </Link>
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label="Delete invoice"
                        onClick={() => setDeleteTarget(inv)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-red-500" />
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        </Card>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Invoice?"
        message={`Remove invoice "${deleteTarget?.invoice_number || deleteTarget?.original_filename}" and its PDF file?`}
        confirmLabel="Delete"
        destructive
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
