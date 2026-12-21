import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Search, CheckCircle2, Edit3 } from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import type { Discrepancy } from "@/types";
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
  Textarea,
} from "@/components/ui/primitives";
import { formatINR } from "@/utils/format";

export function DiscrepanciesPage() {
  const { activeBusiness } = useAppContext();
  const { notify } = useToast();
  const [items, setItems] = useState<Discrepancy[]>([]);
  const [typeFilter, setTypeFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState<Discrepancy | null>(null);
  const [resStatus, setResStatus] = useState("RESOLVED");
  const [resNotes, setResNotes] = useState("");

  const load = useCallback(async () => {
    if (!activeBusiness) return;
    try {
      const data = await api.listDiscrepancies(activeBusiness.id, {
        discrepancy_type: typeFilter,
        resolution_status: statusFilter,
        search: search || undefined,
      });
      setItems(data);
    } catch (err) {
      notify("error", "Failed to load discrepancies", err instanceof Error ? err.message : "");
    }
  }, [activeBusiness?.id, typeFilter, statusFilter, search, notify]);

  useEffect(() => {
    load();
  }, [load]);

  const openResolve = (d: Discrepancy) => {
    setEditing(d);
    setResStatus(d.resolution_status === "OPEN" ? "RESOLVED" : d.resolution_status);
    setResNotes(d.resolution_notes || "");
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await api.updateDiscrepancy(editing.id, {
        resolution_status: resStatus,
        resolution_notes: resNotes,
      });
      notify("success", "Discrepancy updated", `Marked as ${resStatus}.`);
      setEditing(null);
      load();
    } catch (err) {
      notify("error", "Update failed", err instanceof Error ? err.message : "");
    }
  };

  if (!activeBusiness) {
    return (
      <EmptyState
        icon={<AlertTriangle className="h-5 w-5" />}
        title="Select a business profile first"
        description="Review and resolve discrepancies isolated per business."
        action={<Link to="/businesses"><Button>Go to Businesses</Button></Link>}
      />
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Discrepancy Management</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Track unmatched invoices, partial payments, overpayments, duplicates, and unmapped bank credits.
          </p>
        </div>
        <Link to="/reconciliation">
          <Button variant="outline" size="sm">Open Reconciliation Workbench</Button>
        </Link>
      </div>

      <Card>
        <CardContent className="p-3 flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search discrepancy description or notes..."
              className="pl-8 h-8 text-xs"
            />
          </div>
          <Select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="w-52 h-8 text-xs">
            <option value="ALL">All Discrepancy Types</option>
            <option value="UNMATCHED_INVOICE">Unmatched Invoice</option>
            <option value="UNMAPPED_BANK_CREDIT">Unmapped Bank Credit</option>
            <option value="PARTIAL_PAYMENT">Partial Payment</option>
            <option value="OVERPAYMENT">Overpayment</option>
            <option value="DUPLICATE_PAYMENT">Duplicate Payment</option>
            <option value="DUPLICATE_TRANSACTION">Duplicate Transaction</option>
            <option value="DUPLICATE_INVOICE">Duplicate Invoice</option>
            <option value="REQUIRES_MANUAL_REVIEW">Requires Manual Review</option>
          </Select>
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-40 h-8 text-xs">
            <option value="ALL">All Statuses</option>
            <option value="OPEN">Open</option>
            <option value="IN_REVIEW">In Review</option>
            <option value="RESOLVED">Resolved</option>
            <option value="DISMISSED">Dismissed</option>
          </Select>
        </CardContent>
      </Card>

      {items.length === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="h-5 w-5" />}
          title="No discrepancies found"
          description="Either reconciliation has not been run yet or all items match cleanly for the selected filters."
        />
      ) : (
        <Card>
          <Table>
            <thead className="border-b bg-muted/40 text-[11px] uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="text-left px-4 py-2.5 font-medium">Type</th>
                <th className="text-left px-4 py-2.5 font-medium">Description</th>
                <th className="text-right px-4 py-2.5 font-medium">Expected</th>
                <th className="text-right px-4 py-2.5 font-medium">Actual</th>
                <th className="text-right px-4 py-2.5 font-medium">Difference</th>
                <th className="text-left px-4 py-2.5 font-medium">Status</th>
                <th className="text-right px-4 py-2.5 font-medium">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y text-xs">
              {items.map((d) => (
                <tr key={d.id} className="hover:bg-muted/30">
                  <td className="px-4 py-3 whitespace-nowrap">
                    <StatusBadge status={d.discrepancy_type} />
                  </td>
                  <td className="px-4 py-3 max-w-[360px]">
                    <div className="text-foreground">{d.description}</div>
                    {d.resolution_notes && (
                      <div className="text-[11px] text-muted-foreground mt-0.5 italic">Note: {d.resolution_notes}</div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatINR(d.expected_amount)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatINR(d.actual_amount)}</td>
                  <td className="px-4 py-3 text-right tabular-nums font-semibold text-red-600 dark:text-red-400">
                    {formatINR(d.difference_amount)}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={d.resolution_status} />
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Button size="sm" variant="outline" onClick={() => openResolve(d)}>
                      <Edit3 className="h-3.5 w-3.5" /> Update
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}

      <Dialog
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        title="Update Discrepancy Resolution"
        description={editing?.description}
      >
        <form onSubmit={handleUpdate} className="space-y-4">
          <div className="space-y-1">
            <Label>Resolution Status</Label>
            <Select value={resStatus} onChange={(e) => setResStatus(e.target.value)}>
              <option value="OPEN">Open</option>
              <option value="IN_REVIEW">In Review</option>
              <option value="RESOLVED">Resolved</option>
              <option value="DISMISSED">Dismissed</option>
            </Select>
          </div>
          <div className="space-y-1">
            <Label>Resolution Notes</Label>
            <Textarea
              value={resNotes}
              onChange={(e) => setResNotes(e.target.value)}
              placeholder="Document verification, credit note, bank refund, or TDS deduction details..."
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setEditing(null)}>Cancel</Button>
            <Button type="submit">Save Resolution</Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
