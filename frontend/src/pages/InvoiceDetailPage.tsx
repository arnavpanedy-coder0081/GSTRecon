import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Save, RotateCw, Trash2, AlertCircle } from "lucide-react";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import type { Invoice } from "@/types";
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Select,
  Skeleton,
  StatusBadge,
  Textarea,
} from "@/components/ui/primitives";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { formatINR } from "@/utils/format";

export function InvoiceDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { notify } = useToast();
  const invoiceId = Number(id);

  const [invoice, setInvoice] = useState<Invoice | null>(null);
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const load = async () => {
    try {
      const inv = await api.getInvoice(invoiceId);
      setInvoice(inv);
      setForm({
        invoice_number: inv.invoice_number || "",
        invoice_date: inv.invoice_date || "",
        due_date: inv.due_date || "",
        seller_name: inv.seller_name || "",
        buyer_name: inv.buyer_name || "",
        seller_gstin: inv.seller_gstin || "",
        buyer_gstin: inv.buyer_gstin || "",
        category: inv.category || "Sales",
        taxable_amount: inv.taxable_amount,
        cgst_amount: inv.cgst_amount,
        sgst_amount: inv.sgst_amount,
        igst_amount: inv.igst_amount,
        total_amount: inv.total_amount,
        extraction_notes: inv.extraction_notes || "",
      });
    } catch (err) {
      notify("error", "Invoice not found", err instanceof Error ? err.message : "");
    }
  };

  useEffect(() => {
    if (!Number.isFinite(invoiceId)) return;
    load();
    let objectUrl: string | null = null;
    api
      .getInvoiceFileUrl(invoiceId)
      .then((url) => {
        objectUrl = url;
        setPdfUrl(url);
      })
      .catch(() => setPdfUrl(null));
    return () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [invoiceId]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await api.updateInvoice(invoiceId, {
        invoice_number: form.invoice_number || null,
        invoice_date: form.invoice_date || null,
        due_date: form.due_date || null,
        seller_name: form.seller_name || null,
        buyer_name: form.buyer_name || null,
        seller_gstin: form.seller_gstin || null,
        buyer_gstin: form.buyer_gstin || null,
        category: form.category || "Sales",
        taxable_amount: form.taxable_amount || "0.00",
        cgst_amount: form.cgst_amount || "0.00",
        sgst_amount: form.sgst_amount || "0.00",
        igst_amount: form.igst_amount || "0.00",
        total_amount: form.total_amount || "0.00",
        extraction_notes: form.extraction_notes || null,
      });
      setInvoice(updated);
      notify("success", "Invoice saved", "Manual corrections persisted and status updated.");
    } catch (err) {
      notify("error", "Save failed", err instanceof Error ? err.message : "");
    } finally {
      setSaving(false);
    }
  };

  const handleReprocess = async () => {
    try {
      await api.reprocessInvoice(invoiceId);
      notify("info", "Reprocessing queued", "Extracting PDF text/OCR again in background.");
      window.setTimeout(load, 1500);
    } catch (err) {
      notify("error", "Reprocess failed", err instanceof Error ? err.message : "");
    }
  };

  const handleDelete = async () => {
    try {
      await api.deleteInvoice(invoiceId);
      notify("success", "Invoice deleted");
      navigate("/invoices");
    } catch (err) {
      notify("error", "Delete failed", err instanceof Error ? err.message : "");
    }
  };

  if (!invoice) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link to="/invoices">
            <Button variant="outline" size="sm">
              <ArrowLeft className="h-3.5 w-3.5" /> Back
            </Button>
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-bold tracking-tight">
                {invoice.invoice_number || invoice.original_filename}
              </h1>
              <StatusBadge status={invoice.extraction_status} />
              <StatusBadge status={invoice.reconciliation_status} />
            </div>
            <p className="text-xs text-muted-foreground">
              {invoice.original_filename} · Method: {invoice.extraction_method || "—"} · Confidence:{" "}
              {invoice.extraction_confidence.toFixed(0)}%
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={handleReprocess}>
            <RotateCw className="h-3.5 w-3.5" /> Re-extract
          </Button>
          <Button variant="destructive" size="sm" onClick={() => setConfirmDelete(true)}>
            <Trash2 className="h-3.5 w-3.5" /> Delete
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Editable fields */}
        <Card>
          <CardHeader>
            <CardTitle>Extracted Invoice Data</CardTitle>
            <CardDescription>
              Review and manually correct any fields before or after reconciliation. Paid:{" "}
              <strong>{formatINR(invoice.allocated_amount)}</strong> · Remaining:{" "}
              <strong>{formatINR(invoice.remaining_amount)}</strong>
            </CardDescription>
          </CardHeader>
          <CardContent>
            {invoice.extraction_notes && (
              <div className="mb-4 rounded-md border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-800 dark:text-amber-200 flex gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <div className="whitespace-pre-line">{invoice.extraction_notes}</div>
              </div>
            )}

            <form onSubmit={handleSave} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label>Invoice Number</Label>
                  <Input
                    value={form.invoice_number || ""}
                    onChange={(e) => setForm({ ...form, invoice_number: e.target.value })}
                  />
                </div>
                <div className="space-y-1">
                  <Label>Category</Label>
                  <Select
                    value={form.category || "Sales"}
                    onChange={(e) => setForm({ ...form, category: e.target.value })}
                  >
                    <option value="Sales">Sales</option>
                    <option value="Purchase">Purchase</option>
                    <option value="Service">Service</option>
                    <option value="Expense">Expense</option>
                  </Select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label>Invoice Date</Label>
                  <Input
                    type="date"
                    value={form.invoice_date || ""}
                    onChange={(e) => setForm({ ...form, invoice_date: e.target.value })}
                  />
                </div>
                <div className="space-y-1">
                  <Label>Due Date</Label>
                  <Input
                    type="date"
                    value={form.due_date || ""}
                    onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label>Seller Name</Label>
                  <Input
                    value={form.seller_name || ""}
                    onChange={(e) => setForm({ ...form, seller_name: e.target.value })}
                  />
                </div>
                <div className="space-y-1">
                  <Label>Seller GSTIN</Label>
                  <Input
                    className="font-mono uppercase"
                    maxLength={15}
                    value={form.seller_gstin || ""}
                    onChange={(e) => setForm({ ...form, seller_gstin: e.target.value.toUpperCase() })}
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label>Buyer Name</Label>
                  <Input
                    value={form.buyer_name || ""}
                    onChange={(e) => setForm({ ...form, buyer_name: e.target.value })}
                  />
                </div>
                <div className="space-y-1">
                  <Label>Buyer GSTIN</Label>
                  <Input
                    className="font-mono uppercase"
                    maxLength={15}
                    value={form.buyer_gstin || ""}
                    onChange={(e) => setForm({ ...form, buyer_gstin: e.target.value.toUpperCase() })}
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
                <div className="space-y-1">
                  <Label>Taxable (₹)</Label>
                  <Input
                    type="number"
                    step="0.01"
                    value={form.taxable_amount || ""}
                    onChange={(e) => setForm({ ...form, taxable_amount: e.target.value })}
                  />
                </div>
                <div className="space-y-1">
                  <Label>CGST (₹)</Label>
                  <Input
                    type="number"
                    step="0.01"
                    value={form.cgst_amount || ""}
                    onChange={(e) => setForm({ ...form, cgst_amount: e.target.value })}
                  />
                </div>
                <div className="space-y-1">
                  <Label>SGST (₹)</Label>
                  <Input
                    type="number"
                    step="0.01"
                    value={form.sgst_amount || ""}
                    onChange={(e) => setForm({ ...form, sgst_amount: e.target.value })}
                  />
                </div>
                <div className="space-y-1">
                  <Label>IGST (₹)</Label>
                  <Input
                    type="number"
                    step="0.01"
                    value={form.igst_amount || ""}
                    onChange={(e) => setForm({ ...form, igst_amount: e.target.value })}
                  />
                </div>
              </div>

              <div className="space-y-1">
                <Label>Total Invoice Amount (₹)</Label>
                <Input
                  type="number"
                  step="0.01"
                  className="font-semibold"
                  value={form.total_amount || ""}
                  onChange={(e) => setForm({ ...form, total_amount: e.target.value })}
                />
              </div>

              <div className="space-y-1">
                <Label>Notes</Label>
                <Textarea
                  value={form.extraction_notes || ""}
                  onChange={(e) => setForm({ ...form, extraction_notes: e.target.value })}
                />
              </div>

              <div className="flex justify-end pt-2">
                <Button type="submit" disabled={saving}>
                  <Save className="h-3.5 w-3.5" /> {saving ? "Saving..." : "Save Corrections"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Inline PDF preview */}
        <Card className="flex flex-col min-h-[560px]">
          <CardHeader>
            <CardTitle>Document Preview</CardTitle>
            <CardDescription>Stored locally — never transmitted externally</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 flex flex-col">
            {pdfUrl ? (
              <iframe
                src={pdfUrl}
                title="Invoice PDF preview"
                className="w-full flex-1 min-h-[480px] rounded-md border bg-muted"
              />
            ) : (
              <div className="flex-1 flex items-center justify-center rounded-md border border-dashed text-xs text-muted-foreground">
                PDF preview unavailable.
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <ConfirmDialog
        open={confirmDelete}
        title="Delete Invoice?"
        message="This will remove the invoice and its PDF file from local storage."
        confirmLabel="Delete"
        destructive
        onConfirm={handleDelete}
        onCancel={() => setConfirmDelete(false)}
      />
    </div>
  );
}
