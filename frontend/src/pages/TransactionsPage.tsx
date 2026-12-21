import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeftRight, Search, RefreshCw } from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import type { Transaction } from "@/types";
import { Button, Card, CardContent, EmptyState, Input, Select, StatusBadge, Table } from "@/components/ui/primitives";
import { formatDateDDMMYYYY, formatINR } from "@/utils/format";

export function TransactionsPage() {
  const { activeBusiness } = useAppContext();
  const { notify } = useToast();
  const [txns, setTxns] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");

  const load = useCallback(async () => {
    if (!activeBusiness) return;
    setLoading(true);
    try {
      const data = await api.listTransactions(activeBusiness.id, {
        search: search || undefined,
        type: typeFilter,
        status: statusFilter,
      });
      setTxns(data);
    } catch (err) {
      notify("error", "Failed to load transactions", err instanceof Error ? err.message : "");
    } finally {
      setLoading(false);
    }
  }, [activeBusiness?.id, search, typeFilter, statusFilter, notify]);

  useEffect(() => {
    load();
  }, [load]);

  if (!activeBusiness) {
    return (
      <EmptyState
        icon={<ArrowLeftRight className="h-5 w-5" />}
        title="Select a business profile first"
        description="Transactions are scoped strictly to the active business."
        action={<Link to="/businesses"><Button>Go to Businesses</Button></Link>}
      />
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Bank Transactions</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Normalized transaction ledger with duplicate detection and available unallocated credit tracking.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={load} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      <Card>
        <CardContent className="p-3 flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search description or UTR/reference..."
              className="pl-8 h-8 text-xs"
            />
          </div>
          <Select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="w-36 h-8 text-xs">
            <option value="ALL">All Types</option>
            <option value="CREDIT">Credits Only</option>
            <option value="DEBIT">Debits Only</option>
          </Select>
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-44 h-8 text-xs">
            <option value="ALL">All Statuses</option>
            <option value="MATCHED">Matched</option>
            <option value="PARTIALLY_ALLOCATED">Partially Allocated</option>
            <option value="PENDING_REVIEW">Pending Review</option>
            <option value="UNMAPPED">Unmapped</option>
            <option value="DUPLICATE">Duplicate</option>
            <option value="DEBIT">Debit</option>
          </Select>
        </CardContent>
      </Card>

      {txns.length === 0 ? (
        <EmptyState
          icon={<ArrowLeftRight className="h-5 w-5" />}
          title="No transactions found"
          description="Import a bank statement CSV to inspect normalized debit and credit transactions."
          action={<Link to="/statements"><Button size="sm">Import Bank Statement</Button></Link>}
        />
      ) : (
        <Card>
          <Table>
            <thead className="border-b bg-muted/40 text-[11px] uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="text-left px-4 py-2.5 font-medium">Date</th>
                <th className="text-left px-4 py-2.5 font-medium">Description</th>
                <th className="text-left px-4 py-2.5 font-medium">Reference</th>
                <th className="text-right px-4 py-2.5 font-medium">Debit</th>
                <th className="text-right px-4 py-2.5 font-medium">Credit</th>
                <th className="text-right px-4 py-2.5 font-medium">Avail. Credit</th>
                <th className="text-right px-4 py-2.5 font-medium">Balance</th>
                <th className="text-left px-4 py-2.5 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y text-xs">
              {txns.map((t) => (
                <tr key={t.id} className="hover:bg-muted/30">
                  <td className="px-4 py-3 tabular-nums whitespace-nowrap">{formatDateDDMMYYYY(t.transaction_date)}</td>
                  <td className="px-4 py-3 max-w-[300px] truncate" title={t.description}>
                    {t.description}
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-muted-foreground whitespace-nowrap">
                    {t.reference_number || "—"}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-muted-foreground">
                    {Number(t.debit_amount) > 0 ? formatINR(t.debit_amount) : "—"}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums font-medium text-emerald-700 dark:text-emerald-400">
                    {Number(t.credit_amount) > 0 ? formatINR(t.credit_amount) : "—"}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-muted-foreground">
                    {Number(t.credit_amount) > 0 ? formatINR(t.available_credit) : "—"}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {t.balance !== null ? formatINR(t.balance) : "—"}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={t.reconciliation_status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}
    </div>
  );
}
