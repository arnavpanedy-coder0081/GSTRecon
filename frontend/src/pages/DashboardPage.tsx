import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  Legend,
} from "recharts";
import {
  FileText,
  ArrowLeftRight,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Copy,
  HelpCircle,
  IndianRupee,
  Building2,
  RefreshCw,
} from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { api } from "@/services/api";
import type { DashboardData } from "@/types";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, EmptyState, Skeleton } from "@/components/ui/primitives";
import { formatDateTime, formatINR, humanizeStatus } from "@/utils/format";

const PIE_COLORS = ["#10b981", "#f59e0b", "#3b82f6", "#ef4444", "#94a3b8"];
const OVERVIEW_COLORS = ["#10b981", "#f59e0b", "#64748b"];

function KpiCard({
  label,
  value,
  sub,
  icon: Icon,
  accentClass = "text-primary bg-primary/10",
}: {
  label: string;
  value: string | number;
  sub?: string;
  icon: React.ComponentType<{ className?: string }>;
  accentClass?: string;
}) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-muted-foreground">{label}</span>
          <div className={`h-7 w-7 rounded-md flex items-center justify-center ${accentClass}`}>
            <Icon className="h-3.5 w-3.5" />
          </div>
        </div>
        <div className="text-2xl font-bold tracking-tight tabular-nums mt-2 text-foreground">{value}</div>
        {sub && <div className="text-[11px] text-muted-foreground mt-0.5 tabular-nums">{sub}</div>}
      </CardContent>
    </Card>
  );
}

export function DashboardPage() {
  const { activeBusiness } = useAppContext();
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    if (!activeBusiness) {
      setData(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await api.getDashboard(activeBusiness.id);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [activeBusiness?.id]);

  if (!activeBusiness) {
    return (
      <EmptyState
        icon={<Building2 className="h-5 w-5" />}
        title="Welcome to GSTRecon"
        description="Create a business profile to start uploading GST invoices, importing bank statements, and automating reconciliation."
        action={
          <Link to="/businesses">
            <Button>Create Business Profile</Button>
          </Link>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-foreground">Financial Reconciliation Dashboard</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            {activeBusiness.business_name}
            {activeBusiness.gstin ? ` · GSTIN ${activeBusiness.gstin}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={load} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Link to="/reconciliation">
            <Button size="sm">Run Reconciliation</Button>
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      {loading && !data ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
          {Array.from({ length: 10 }).map((_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
      ) : data ? (
        <>
          {/* KPI Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <KpiCard
              label="Total Invoices"
              value={data.kpis.total_invoices}
              sub={formatINR(data.kpis.total_invoiced_amount)}
              icon={FileText}
            />
            <KpiCard
              label="Bank Transactions"
              value={data.kpis.total_transactions}
              sub={`Credits ${formatINR(data.kpis.total_credit_amount)}`}
              icon={ArrowLeftRight}
              accentClass="text-blue-600 bg-blue-500/10"
            />
            <KpiCard
              label="Matched Invoices"
              value={data.kpis.matched_invoices}
              sub={`${data.kpis.reconciliation_percentage.toFixed(1)}% reconciled`}
              icon={CheckCircle2}
              accentClass="text-emerald-600 bg-emerald-500/10"
            />
            <KpiCard
              label="Unmatched Invoices"
              value={data.kpis.unmatched_invoices}
              sub={`${data.kpis.pending_review_invoices} pending review`}
              icon={AlertCircle}
              accentClass="text-amber-600 bg-amber-500/10"
            />
            <KpiCard
              label="Partial Payments"
              value={data.kpis.partial_payments}
              sub={`${data.kpis.overpaid_invoices} overpaid`}
              icon={HelpCircle}
              accentClass="text-amber-600 bg-amber-500/10"
            />
            <KpiCard
              label="Duplicate Alerts"
              value={data.kpis.duplicate_alerts}
              sub={`${data.kpis.duplicate_transactions} duplicate txns`}
              icon={Copy}
              accentClass="text-red-600 bg-red-500/10"
            />
            <KpiCard
              label="Unmapped Credits"
              value={data.kpis.unmapped_credits}
              sub="Credits without invoice"
              icon={AlertTriangle}
              accentClass="text-orange-600 bg-orange-500/10"
            />
            <KpiCard
              label="Total Reconciled"
              value={formatINR(data.kpis.total_reconciled_amount)}
              sub="Approved allocations"
              icon={IndianRupee}
              accentClass="text-emerald-600 bg-emerald-500/10"
            />
            <KpiCard
              label="Open Discrepancy"
              value={formatINR(data.kpis.total_discrepancy_amount)}
              sub={`${data.kpis.open_discrepancies} open item(s)`}
              icon={AlertTriangle}
              accentClass="text-red-600 bg-red-500/10"
            />
            <KpiCard
              label="Reconciliation Rate"
              value={`${data.kpis.reconciliation_percentage.toFixed(1)}%`}
              sub="Matched / Total Invoices"
              icon={CheckCircle2}
              accentClass="text-primary bg-primary/10"
            />
          </div>

          {/* Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card>
              <CardHeader>
                <CardTitle>Monthly Transaction Summary</CardTitle>
                <CardDescription>Invoiced value vs bank credits and debits (INR)</CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                {data.charts.monthly_summary.length === 0 ? (
                  <div className="h-full flex items-center justify-center text-xs text-muted-foreground">
                    Upload invoices and import a bank statement to populate monthly trends.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.charts.monthly_summary}>
                      <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                      <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v: number) => formatINR(v)} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="invoiced" name="Invoiced" fill="#3b82f6" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="credits" name="Credits" fill="#10b981" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="debits" name="Debits" fill="#94a3b8" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Matched vs Unmatched Invoices</CardTitle>
                <CardDescription>Current reconciliation status breakdown across invoices</CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                {data.kpis.total_invoices === 0 ? (
                  <div className="h-full flex items-center justify-center text-xs text-muted-foreground">
                    No invoices uploaded yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={data.charts.matched_vs_unmatched.filter((d) => d.value > 0)}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="50%"
                        innerRadius={52}
                        outerRadius={82}
                        paddingAngle={2}
                      >
                        {data.charts.matched_vs_unmatched
                          .filter((d) => d.value > 0)
                          .map((entry, idx) => (
                            <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                          ))}
                      </Pie>
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                    </PieChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Payment Reconciliation Overview</CardTitle>
                <CardDescription>Reconciled, pending review, and outstanding value (INR)</CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.charts.reconciliation_overview} layout="vertical" margin={{ left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                    <XAxis type="number" tick={{ fontSize: 11 }} />
                    <YAxis type="category" dataKey="name" tick={{ fontSize: 11 }} width={100} />
                    <Tooltip formatter={(v: number) => formatINR(v)} />
                    <Bar dataKey="amount" name="Amount (INR)" radius={[0, 4, 4, 0]}>
                      {data.charts.reconciliation_overview.map((entry, i) => (
                        <Cell key={entry.name} fill={OVERVIEW_COLORS[i % OVERVIEW_COLORS.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Discrepancy Distribution</CardTitle>
                <CardDescription>Count of active discrepancies grouped by category</CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                {data.charts.discrepancy_distribution.length === 0 ? (
                  <div className="h-full flex items-center justify-center text-xs text-muted-foreground">
                    No active discrepancies recorded.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={data.charts.discrepancy_distribution.map((d) => ({
                        name: humanizeStatus(d.type),
                        count: d.count,
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                      <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-12} textAnchor="end" height={48} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" name="Items" fill="#ef4444" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Recent Activity */}
          <Card>
            <CardHeader>
              <CardTitle>Recent Activity</CardTitle>
              <CardDescription>Latest audited actions for this business</CardDescription>
            </CardHeader>
            <CardContent>
              {data.recent_activity.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">No activity recorded yet.</p>
              ) : (
                <div className="divide-y">
                  {data.recent_activity.map((item) => (
                    <div key={item.id} className="py-2.5 flex items-start justify-between gap-4 text-xs">
                      <div className="min-w-0">
                        <span className="font-medium text-foreground">{humanizeStatus(item.action)}</span>
                        {item.details && (
                          <span className="text-muted-foreground ml-2 break-words">{item.details}</span>
                        )}
                      </div>
                      <span className="text-muted-foreground whitespace-nowrap tabular-nums">
                        {formatDateTime(item.created_at)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
