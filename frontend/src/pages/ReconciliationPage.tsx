import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  GitCompareArrows,
  Play,
  Check,
  X,
  Info,
  Link2,
  Layers,
  Plus,
  Trash2,
} from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import type { Invoice, ReconciliationMatch, Transaction } from "@/types";
import {
  Badge,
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
  Textarea,
} from "@/components/ui/primitives";
import { formatDateDDMMYYYY, formatINR, humanizeStatus, toNumber } from "@/utils/format";

export function ReconciliationPage() {
  const { activeBusiness, refreshJobs } = useAppContext();
  const { notify } = useToast();

  const [matches, setMatches] = useState<ReconciliationMatch[]>([]);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [reviewFilter, setReviewFilter] = useState("ALL");
  const [running, setRunning] = useState(false);

  const [selected, setSelected] = useState<ReconciliationMatch | null>(null);
  const [manualOpen, setManualOpen] = useState(false);
  const [multiOpen, setMultiOpen] = useState(false);

  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [credits, setCredits] = useState<Transaction[]>([]);
  const [manualForm, setManualForm] = useState({ invoice_id: "", transaction_id: "", matched_amount: "", notes: "" });
  const [multiTxnId, setMultiTxnId] = useState("");
  const [multiRows, setMultiRows] = useState<{ invoice_id: string; amount: string }[]>([{ invoice_id: "", amount: "" }]);
  const [multiNotes, setMultiNotes] = useState("");

  const load = useCallback(async () => {
    if (!activeBusiness) return;
    try {
      const data = await api.listMatches(activeBusiness.id, {
        match_status: statusFilter,
        review_status: reviewFilter,
      });
      setMatches(data);
    } catch (err) {
      notify("error", "Failed to load matches", err instanceof Error ? err.message : "");
    }
  }, [activeBusiness?.id, statusFilter, reviewFilter, notify]);

  const loadOptions = async () => {
    if (!activeBusiness) return;
    const [inv, txn] = await Promise.all([
      api.listInvoices(activeBusiness.id),
      api.listTransactions(activeBusiness.id, { type: "CREDIT" }),
    ]);
    setInvoices(inv);
    setCredits(txn.filter((t) => !t.is_duplicate && toNumber(t.available_credit) > 0));
  };

  useEffect(() => {
    load();
  }, [load]);

  const handleRun = async () => {
    if (!activeBusiness) return;
    setRunning(true);
    try {
      await api.startReconciliation(activeBusiness.id, true);
      notify("info", "Reconciliation started", "Matching invoices against bank credits in background.");
      await refreshJobs();
      window.setTimeout(load, 900);
      window.setTimeout(load, 2200);
    } catch (err) {
      notify("error", "Failed to start reconciliation", err instanceof Error ? err.message : "");
    } finally {
      setRunning(false);
    }
  };

  const handleApprove = async (m: ReconciliationMatch) => {
    try {
      await api.approveMatch(m.id);
      notify("success", "Match approved", `Allocated ${formatINR(m.matched_amount)}.`);
      setSelected(null);
      load();
    } catch (err) {
      notify("error", "Approval blocked", err instanceof Error ? err.message : "");
    }
  };

  const handleReject = async (m: ReconciliationMatch) => {
    try {
      await api.rejectMatch(m.id);
      notify("info", "Match rejected", "This candidate will be excluded from future runs.");
      setSelected(null);
      load();
    } catch (err) {
      notify("error", "Reject failed", err instanceof Error ? err.message : "");
    }
  };

  const handleManualLink = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeBusiness) return;
    try {
      await api.manualMatch({
        business_id: activeBusiness.id,
        invoice_id: Number(manualForm.invoice_id),
        transaction_id: Number(manualForm.transaction_id),
        matched_amount: manualForm.matched_amount || undefined,
        notes: manualForm.notes || undefined,
      });
      notify("success", "Manual match created", "Invoice and transaction linked and approved.");
      setManualOpen(false);
      setManualForm({ invoice_id: "", transaction_id: "", matched_amount: "", notes: "" });
      load();
    } catch (err) {
      notify("error", "Manual link failed", err instanceof Error ? err.message : "");
    }
  };

  const handleMultiAllocate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeBusiness) return;
    try {
      await api.multiInvoiceAllocate({
        business_id: activeBusiness.id,
        transaction_id: Number(multiTxnId),
        allocations: multiRows
          .filter((r) => r.invoice_id && toNumber(r.amount) > 0)
          .map((r) => ({ invoice_id: Number(r.invoice_id), amount: r.amount })),
        notes: multiNotes || undefined,
      });
      notify("success", "Multi-invoice allocation saved");
      setMultiOpen(false);
      setMultiTxnId("");
      setMultiRows([{ invoice_id: "", amount: "" }]);
      setMultiNotes("");
      load();
    } catch (err) {
      notify("error", "Allocation failed", err instanceof Error ? err.message : "");
    }
  };

  if (!activeBusiness) {
    return (
      <EmptyState
        icon={<GitCompareArrows className="h-5 w-5" />}
        title="Select a business profile first"
        description="Run automated reconciliation independently for each business."
        action={<Link to="/businesses"><Button>Go to Businesses</Button></Link>}
      />
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Reconciliation Engine</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Hybrid rule-based + fuzzy matching with full explainability. Uncertain matches always require human review.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={async () => {
              await loadOptions();
              setManualOpen(true);
            }}
          >
            <Link2 className="h-3.5 w-3.5" /> Manual Match
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={async () => {
              await loadOptions();
              setMultiOpen(true);
            }}
          >
            <Layers className="h-3.5 w-3.5" /> Split Payment
          </Button>
          <Button size="sm" onClick={handleRun} disabled={running}>
            <Play className="h-3.5 w-3.5" /> {running ? "Starting..." : "Run Auto Reconciliation"}
          </Button>
        </div>
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="p-3 flex flex-wrap items-center gap-3">
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-52 h-8 text-xs">
            <option value="ALL">All Match Categories</option>
            <option value="EXACT_MATCH">Exact Match</option>
            <option value="STRONG_CANDIDATE">Strong Candidate</option>
            <option value="PARTIAL_PAYMENT">Partial Payment</option>
            <option value="OVERPAYMENT">Overpayment</option>
            <option value="DUPLICATE_PAYMENT">Duplicate Payment</option>
            <option value="MANUAL_REVIEW_REQUIRED">Manual Review Required</option>
            <option value="MANUAL_MATCH">Manual Match</option>
          </Select>
          <Select value={reviewFilter} onChange={(e) => setReviewFilter(e.target.value)} className="w-40 h-8 text-xs">
            <option value="ALL">All Reviews</option>
            <option value="PENDING">Pending</option>
            <option value="APPROVED">Approved</option>
            <option value="REJECTED">Rejected</option>
          </Select>
          <Button variant="ghost" size="sm" onClick={load}>Refresh</Button>
        </CardContent>
      </Card>

      {matches.length === 0 ? (
        <EmptyState
          icon={<GitCompareArrows className="h-5 w-5" />}
          title="No reconciliation matches yet"
          description="Click 'Run Auto Reconciliation' after uploading invoices and importing a bank statement CSV."
        />
      ) : (
        <Card>
          <Table>
            <thead className="border-b bg-muted/40 text-[11px] uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="text-left px-4 py-2.5 font-medium">Invoice</th>
                <th className="text-left px-4 py-2.5 font-medium">Bank Transaction</th>
                <th className="text-right px-4 py-2.5 font-medium">Allocated</th>
                <th className="text-center px-4 py-2.5 font-medium">Confidence</th>
                <th className="text-left px-4 py-2.5 font-medium">Category</th>
                <th className="text-left px-4 py-2.5 font-medium">Review</th>
                <th className="text-right px-4 py-2.5 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y text-xs">
              {matches.map((m) => (
                <tr key={m.id} className="hover:bg-muted/30">
                  <td className="px-4 py-3">
                    <div className="font-medium text-foreground">{m.invoice_number || `Inv #${m.invoice_id}`}</div>
                    <div className="text-[11px] text-muted-foreground tabular-nums">
                      {formatDateDDMMYYYY(m.invoice_date)} · {formatINR(m.invoice_total)}
                    </div>
                  </td>
                  <td className="px-4 py-3 max-w-[260px]">
                    <div className="truncate font-medium" title={m.transaction_description || ""}>
                      {m.transaction_description || `Txn #${m.transaction_id}`}
                    </div>
                    <div className="text-[11px] text-muted-foreground tabular-nums">
                      {formatDateDDMMYYYY(m.transaction_date)} · {m.transaction_reference || "No ref"}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums font-semibold">
                    {formatINR(m.matched_amount)}
                  </td>
                  <td className="px-4 py-3 text-center">
                    <Badge tone={m.confidence_score >= 85 ? "success" : m.confidence_score >= 65 ? "warning" : "neutral"}>
                      {m.confidence_score.toFixed(0)}%
                    </Badge>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={m.match_status} />
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={m.review_status} />
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    <Button size="icon" variant="ghost" aria-label="Inspect evidence" onClick={() => setSelected(m)}>
                      <Info className="h-3.5 w-3.5" />
                    </Button>
                    {m.review_status === "PENDING" && (
                      <>
                        <Button size="icon" variant="ghost" aria-label="Approve match" onClick={() => handleApprove(m)}>
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
                        </Button>
                        <Button size="icon" variant="ghost" aria-label="Reject match" onClick={() => handleReject(m)}>
                          <X className="h-3.5 w-3.5 text-red-500" />
                        </Button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}

      {/* Evidence Drawer Dialog */}
      <Dialog
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title="Match Evidence & Audit Explanation"
        description={selected ? `${humanizeStatus(selected.match_status)} · Confidence ${selected.confidence_score.toFixed(0)}%` : ""}
        maxWidth="max-w-xl"
      >
        {selected && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-md border p-3 bg-muted/30">
              <div>
                <div className="text-muted-foreground">Invoice</div>
                <div className="font-semibold text-sm">{selected.invoice_number || `#${selected.invoice_id}`}</div>
                <div>{formatINR(selected.invoice_total)} · {formatDateDDMMYYYY(selected.invoice_date)}</div>
                <div className="text-muted-foreground mt-0.5">{selected.buyer_name || selected.seller_name || ""}</div>
              </div>
              <div>
                <div className="text-muted-foreground">Bank Credit</div>
                <div className="font-semibold text-sm">{formatINR(selected.transaction_credit)}</div>
                <div>{formatDateDDMMYYYY(selected.transaction_date)} · {selected.transaction_reference || "No ref"}</div>
                <div className="text-muted-foreground mt-0.5 line-clamp-2">{selected.transaction_description}</div>
              </div>
            </div>

            {selected.evidence.score_breakdown && (
              <div>
                <div className="font-semibold mb-2">Score Breakdown</div>
                <div className="grid grid-cols-5 gap-2">
                  {Object.entries(selected.evidence.score_breakdown).map(([k, v]) => (
                    <div key={k} className="rounded border p-2 text-center">
                      <div className="text-[10px] uppercase text-muted-foreground">{k}</div>
                      <div className="font-bold tabular-nums mt-0.5">+{v}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {selected.evidence.reasons && selected.evidence.reasons.length > 0 && (
              <div>
                <div className="font-semibold mb-1.5">Supporting Reasons</div>
                <ul className="space-y-1 list-disc list-inside text-foreground">
                  {selected.evidence.reasons.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            )}

            {selected.evidence.warnings && selected.evidence.warnings.length > 0 && (
              <div className="rounded-md border border-amber-500/30 bg-amber-500/10 p-3">
                <div className="font-semibold text-amber-800 dark:text-amber-300 mb-1">Warnings</div>
                <ul className="space-y-1 list-disc list-inside text-amber-800 dark:text-amber-200">
                  {selected.evidence.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {selected.review_status === "PENDING" && (
              <div className="flex justify-end gap-2 pt-2 border-t">
                <Button variant="outline" onClick={() => handleReject(selected)}>
                  <X className="h-3.5 w-3.5" /> Reject
                </Button>
                <Button onClick={() => handleApprove(selected)}>
                  <Check className="h-3.5 w-3.5" /> Approve Match
                </Button>
              </div>
            )}
          </div>
        )}
      </Dialog>

      {/* Manual Link Dialog */}
      <Dialog open={manualOpen} onClose={() => setManualOpen(false)} title="Manually Link Invoice & Transaction">
        <form onSubmit={handleManualLink} className="space-y-3">
          <div className="space-y-1">
            <Label>Invoice *</Label>
            <Select
              required
              value={manualForm.invoice_id}
              onChange={(e) => setManualForm({ ...manualForm, invoice_id: e.target.value })}
            >
              <option value="">Select invoice...</option>
              {invoices.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.invoice_number || i.original_filename} — Remaining {formatINR(i.remaining_amount)}
                </option>
              ))}
            </Select>
          </div>
          <div className="space-y-1">
            <Label>Bank Credit Transaction *</Label>
            <Select
              required
              value={manualForm.transaction_id}
              onChange={(e) => setManualForm({ ...manualForm, transaction_id: e.target.value })}
            >
              <option value="">Select credit transaction...</option>
              {credits.map((t) => (
                <option key={t.id} value={t.id}>
                  {formatDateDDMMYYYY(t.transaction_date)} · {formatINR(t.available_credit)} avail — {t.description.slice(0, 42)}
                </option>
              ))}
            </Select>
          </div>
          <div className="space-y-1">
            <Label>Allocation Amount (optional — defaults to min remaining/available)</Label>
            <Input
              type="number"
              step="0.01"
              value={manualForm.matched_amount}
              onChange={(e) => setManualForm({ ...manualForm, matched_amount: e.target.value })}
            />
          </div>
          <div className="space-y-1">
            <Label>Adjustment Notes</Label>
            <Textarea
              value={manualForm.notes}
              onChange={(e) => setManualForm({ ...manualForm, notes: e.target.value })}
              placeholder="Explain why this manual match is valid..."
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setManualOpen(false)}>Cancel</Button>
            <Button type="submit">Link &amp; Approve</Button>
          </div>
        </form>
      </Dialog>

      {/* Multi-Invoice Split Allocation Dialog */}
      <Dialog
        open={multiOpen}
        onClose={() => setMultiOpen(false)}
        title="Allocate One Transaction to Multiple Invoices"
        description="Total allocated amount can never exceed the transaction's available credit."
        maxWidth="max-w-xl"
      >
        <form onSubmit={handleMultiAllocate} className="space-y-3">
          <div className="space-y-1">
            <Label>Bank Credit Transaction *</Label>
            <Select required value={multiTxnId} onChange={(e) => setMultiTxnId(e.target.value)}>
              <option value="">Select credit transaction...</option>
              {credits.map((t) => (
                <option key={t.id} value={t.id}>
                  {formatDateDDMMYYYY(t.transaction_date)} · {formatINR(t.available_credit)} avail — {t.description.slice(0, 40)}
                </option>
              ))}
            </Select>
          </div>
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label>Invoice Allocations</Label>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setMultiRows((r) => [...r, { invoice_id: "", amount: "" }])}
              >
                <Plus className="h-3.5 w-3.5" /> Add Invoice
              </Button>
            </div>
            {multiRows.map((row, idx) => (
              <div key={idx} className="flex gap-2">
                <Select
                  required
                  className="flex-1"
                  value={row.invoice_id}
                  onChange={(e) => {
                    const next = [...multiRows];
                    next[idx].invoice_id = e.target.value;
                    setMultiRows(next);
                  }}
                >
                  <option value="">Invoice...</option>
                  {invoices.map((i) => (
                    <option key={i.id} value={i.id}>
                      {i.invoice_number || i.original_filename} ({formatINR(i.remaining_amount)})
                    </option>
                  ))}
                </Select>
                <Input
                  required
                  type="number"
                  step="0.01"
                  placeholder="Amount"
                  className="w-32"
                  value={row.amount}
                  onChange={(e) => {
                    const next = [...multiRows];
                    next[idx].amount = e.target.value;
                    setMultiRows(next);
                  }}
                />
                {multiRows.length > 1 && (
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    onClick={() => setMultiRows((r) => r.filter((_, i) => i !== idx))}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-red-500" />
                  </Button>
                )}
              </div>
            ))}
          </div>
          <div className="space-y-1">
            <Label>Notes</Label>
            <Textarea value={multiNotes} onChange={(e) => setMultiNotes(e.target.value)} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setMultiOpen(false)}>Cancel</Button>
            <Button type="submit">Save Allocations</Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
