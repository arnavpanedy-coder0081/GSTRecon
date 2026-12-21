import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Landmark, Upload, Trash2, Columns, AlertCircle } from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import type { BankStatement, ColumnMapping, StatementPreviewResponse } from "@/types";
import {
  Button,
  Card,
  CardContent,
  Dialog,
  EmptyState,
  Input,
  Label,
  Select,
  StatusBadge,
  Table,
} from "@/components/ui/primitives";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { formatDateTime } from "@/utils/format";

export function BankStatementsPage() {
  const { activeBusiness, refreshBusinesses } = useAppContext();
  const { notify } = useToast();
  const fileRef = useRef<HTMLInputElement>(null);

  const [statements, setStatements] = useState<BankStatement[]>([]);
  const [bankName, setBankName] = useState("");
  const [period, setPeriod] = useState("");
  const [uploading, setUploading] = useState(false);

  const [preview, setPreview] = useState<StatementPreviewResponse | null>(null);
  const [amountMode, setAmountMode] = useState<"SPLIT" | "SINGLE">("SPLIT");
  const [mapping, setMapping] = useState<ColumnMapping>({
    transaction_date: "",
    description: "",
    reference_number: "",
    debit_amount: "",
    credit_amount: "",
    amount: "",
    type_column: "",
    balance: "",
  });
  const [importing, setImporting] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<BankStatement | null>(null);
  const [errorDialog, setErrorDialog] = useState<BankStatement | null>(null);

  const load = useCallback(async () => {
    if (!activeBusiness) return;
    try {
      const data = await api.listStatements(activeBusiness.id);
      setStatements(data);
    } catch (err) {
      notify("error", "Failed to load statements", err instanceof Error ? err.message : "");
    }
  }, [activeBusiness?.id, notify]);

  useEffect(() => {
    load();
  }, [load]);

  const openMapping = (p: StatementPreviewResponse) => {
    setPreview(p);
    const s = p.suggested_mapping;
    const hasSplit = Boolean(s.debit_amount || s.credit_amount);
    setAmountMode(hasSplit || !s.amount ? "SPLIT" : "SINGLE");
    setMapping({
      transaction_date: s.transaction_date || p.columns[0] || "",
      description: s.description || p.columns[1] || p.columns[0] || "",
      reference_number: s.reference_number || "",
      debit_amount: s.debit_amount || "",
      credit_amount: s.credit_amount || "",
      amount: s.amount || "",
      type_column: s.type_column || "",
      balance: s.balance || "",
    });
  };

  const handleUpload = async (file: File) => {
    if (!activeBusiness) return;
    setUploading(true);
    try {
      const p = await api.uploadStatement(activeBusiness.id, file, bankName, period);
      notify("success", "Statement uploaded", "Verify detected column mapping to import transactions.");
      setBankName("");
      setPeriod("");
      openMapping(p);
      await load();
    } catch (err) {
      notify("error", "Upload failed", err instanceof Error ? err.message : "");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handleImport = async () => {
    if (!preview) return;
    setImporting(true);
    try {
      const payload: ColumnMapping = {
        transaction_date: mapping.transaction_date,
        description: mapping.description,
        reference_number: mapping.reference_number || null,
        balance: mapping.balance || null,
        debit_amount: amountMode === "SPLIT" ? mapping.debit_amount || null : null,
        credit_amount: amountMode === "SPLIT" ? mapping.credit_amount || null : null,
        amount: amountMode === "SINGLE" ? mapping.amount || null : null,
        type_column: amountMode === "SINGLE" ? mapping.type_column || null : null,
      };
      const imported = await api.importStatement(preview.statement_id, payload);
      notify(
        "success",
        "Statement imported",
        `${imported.imported_rows} transactions saved (${imported.duplicate_rows} duplicates flagged, ${imported.invalid_rows} invalid rows skipped).`,
      );
      setPreview(null);
      await load();
      await refreshBusinesses();
    } catch (err) {
      notify("error", "Import failed", err instanceof Error ? err.message : "");
    } finally {
      setImporting(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteStatement(deleteTarget.id);
      notify("success", "Statement deleted");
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
        icon={<Landmark className="h-5 w-5" />}
        title="Select a business profile first"
        description="Bank statements are strictly isolated per business."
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
      <div>
        <h1 className="text-xl font-bold tracking-tight">Bank Statements</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Import CSV statements from any Indian bank with automatic delimiter detection, manual column mapping, and duplicate detection.
        </p>
      </div>

      {/* Upload Bar */}
      <Card>
        <CardContent className="p-4 flex flex-wrap items-end gap-3">
          <div className="space-y-1 flex-1 min-w-[160px]">
            <Label>Bank Name (optional)</Label>
            <Input
              placeholder="e.g. HDFC, ICICI, SBI, Axis"
              value={bankName}
              onChange={(e) => setBankName(e.target.value)}
            />
          </div>
          <div className="space-y-1 flex-1 min-w-[160px]">
            <Label>Statement Period (optional)</Label>
            <Input
              placeholder="e.g. Apr 2026"
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
            />
          </div>
          <Button onClick={() => fileRef.current?.click()} disabled={uploading}>
            <Upload className="h-4 w-4" /> {uploading ? "Uploading..." : "Upload CSV Statement"}
          </Button>
          <input
            ref={fileRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0])}
          />
        </CardContent>
      </Card>

      {statements.length === 0 ? (
        <EmptyState
          icon={<Landmark className="h-5 w-5" />}
          title="No bank statements uploaded"
          description="Upload a CSV statement to preview columns, map Debit/Credit fields, and normalize transactions."
        />
      ) : (
        <Card>
          <Table>
            <thead className="border-b bg-muted/40 text-[11px] uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="text-left px-4 py-2.5 font-medium">Statement</th>
                <th className="text-left px-4 py-2.5 font-medium">Bank / Period</th>
                <th className="text-left px-4 py-2.5 font-medium">Status</th>
                <th className="text-right px-4 py-2.5 font-medium">Rows</th>
                <th className="text-right px-4 py-2.5 font-medium">Duplicates</th>
                <th className="text-right px-4 py-2.5 font-medium">Invalid</th>
                <th className="text-left px-4 py-2.5 font-medium">Uploaded</th>
                <th className="text-right px-4 py-2.5 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y text-xs">
              {statements.map((st) => (
                <tr key={st.id} className="hover:bg-muted/30">
                  <td className="px-4 py-3 font-medium">{st.statement_name}</td>
                  <td className="px-4 py-3 text-muted-foreground">
                    {st.bank_name || "—"} {st.statement_period ? `· ${st.statement_period}` : ""}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={st.import_status} />
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {st.import_status === "IMPORTED" ? `${st.imported_rows}/${st.total_rows}` : st.total_rows}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">{st.duplicate_rows}</td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {st.invalid_rows > 0 ? (
                      <button
                        className="text-amber-600 underline font-medium"
                        onClick={() => setErrorDialog(st)}
                      >
                        {st.invalid_rows}
                      </button>
                    ) : (
                      0
                    )}
                  </td>
                  <td className="px-4 py-3 tabular-nums text-muted-foreground">
                    {formatDateTime(st.imported_at)}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    {st.import_status !== "IMPORTED" && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={async () => {
                          try {
                            const p = await api.previewStatement(st.id);
                            openMapping(p);
                          } catch (err) {
                            notify("error", "Preview failed", err instanceof Error ? err.message : "");
                          }
                        }}
                      >
                        <Columns className="h-3.5 w-3.5" /> Map Columns
                      </Button>
                    )}
                    <Button
                      size="icon"
                      variant="ghost"
                      aria-label="Delete statement"
                      onClick={() => setDeleteTarget(st)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-red-500" />
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}

      {/* Column Mapping Dialog */}
      <Dialog
        open={Boolean(preview)}
        onClose={() => setPreview(null)}
        title="Map Bank Statement Columns"
        description={
          preview
            ? `Detected encoding: ${preview.detected_encoding} · Delimiter: "${preview.detected_delimiter === "\t" ? "TAB" : preview.detected_delimiter}" · ${preview.total_estimated_rows} rows`
            : ""
        }
        maxWidth="max-w-3xl"
      >
        {preview && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label>Transaction Date *</Label>
                <Select
                  value={mapping.transaction_date}
                  onChange={(e) => setMapping({ ...mapping, transaction_date: e.target.value })}
                >
                  {preview.columns.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Description / Narration *</Label>
                <Select
                  value={mapping.description}
                  onChange={(e) => setMapping({ ...mapping, description: e.target.value })}
                >
                  {preview.columns.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Reference / UTR Number</Label>
                <Select
                  value={mapping.reference_number || ""}
                  onChange={(e) => setMapping({ ...mapping, reference_number: e.target.value })}
                >
                  <option value="">— None —</option>
                  {preview.columns.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Running Balance</Label>
                <Select
                  value={mapping.balance || ""}
                  onChange={(e) => setMapping({ ...mapping, balance: e.target.value })}
                >
                  <option value="">— None —</option>
                  {preview.columns.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </Select>
              </div>
            </div>

            <div className="flex items-center gap-2 pt-1">
              <span className="text-xs font-medium">Amount Format:</span>
              <Button
                size="sm"
                variant={amountMode === "SPLIT" ? "default" : "outline"}
                onClick={() => setAmountMode("SPLIT")}
              >
                Separate Debit / Credit
              </Button>
              <Button
                size="sm"
                variant={amountMode === "SINGLE" ? "default" : "outline"}
                onClick={() => setAmountMode("SINGLE")}
              >
                Single Amount + Dr/Cr
              </Button>
            </div>

            {amountMode === "SPLIT" ? (
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label>Debit / Withdrawal Column</Label>
                  <Select
                    value={mapping.debit_amount || ""}
                    onChange={(e) => setMapping({ ...mapping, debit_amount: e.target.value })}
                  >
                    <option value="">— None —</option>
                    {preview.columns.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label>Credit / Deposit Column</Label>
                  <Select
                    value={mapping.credit_amount || ""}
                    onChange={(e) => setMapping({ ...mapping, credit_amount: e.target.value })}
                  >
                    <option value="">— None —</option>
                    {preview.columns.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </Select>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label>Amount Column *</Label>
                  <Select
                    value={mapping.amount || ""}
                    onChange={(e) => setMapping({ ...mapping, amount: e.target.value })}
                  >
                    <option value="">— Select —</option>
                    {preview.columns.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label>Dr/Cr Type Column</Label>
                  <Select
                    value={mapping.type_column || ""}
                    onChange={(e) => setMapping({ ...mapping, type_column: e.target.value })}
                  >
                    <option value="">— Sign (+/-) —</option>
                    {preview.columns.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </Select>
                </div>
              </div>
            )}

            {/* Preview sample rows */}
            <div>
              <Label className="block mb-1.5">Sample Rows Preview</Label>
              <div className="rounded-md border overflow-x-auto max-h-48">
                <table className="w-full text-[11px]">
                  <thead className="bg-muted border-b">
                    <tr>
                      {preview.columns.map((c) => (
                        <th key={c} className="text-left px-2.5 py-1.5 font-medium whitespace-nowrap">
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {preview.sample_rows.map((row, idx) => (
                      <tr key={idx}>
                        {preview.columns.map((c) => (
                          <td key={c} className="px-2.5 py-1.5 whitespace-nowrap max-w-[180px] truncate">
                            {String(row[c] ?? "")}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setPreview(null)}>Cancel</Button>
              <Button onClick={handleImport} disabled={importing}>
                {importing ? "Importing..." : "Import Transactions"}
              </Button>
            </div>
          </div>
        )}
      </Dialog>

      <Dialog
        open={Boolean(errorDialog)}
        onClose={() => setErrorDialog(null)}
        title="Invalid CSV Rows"
        description={errorDialog?.statement_name}
      >
        <div className="space-y-2">
          {errorDialog?.validation_errors.map((e, i) => (
            <div key={i} className="flex items-start gap-2 text-xs p-2 rounded bg-muted/50">
              <AlertCircle className="h-3.5 w-3.5 text-amber-600 shrink-0 mt-0.5" />
              <span>
                <strong>Row {e.row}:</strong> {e.error}
              </span>
            </div>
          ))}
        </div>
      </Dialog>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Bank Statement?"
        message={`This will delete "${deleteTarget?.statement_name}" and all its imported transactions.`}
        confirmLabel="Delete"
        destructive
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
