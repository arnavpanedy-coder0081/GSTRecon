/** Typed REST API client communicating with the local GSTRecon FastAPI backend. */

import type {
  AppSettings,
  AuditLog,
  BackupEntry,
  BankStatement,
  Business,
  ColumnMapping,
  DashboardData,
  Discrepancy,
  Invoice,
  InvoiceUploadResponse,
  Job,
  MatchingRule,
  ReconciliationMatch,
  ReportRecord,
  StatementPreviewResponse,
  SystemInfo,
  Transaction,
} from "@/types";

interface TauriBackendInfo {
  base_url: string;
  token: string;
}

declare global {
  interface Window {
    __GSTRECON_API_URL__?: string;
    __GSTRECON_AUTH_TOKEN__?: string;
    __TAURI_INTERNALS__?: {
      invoke?: (cmd: string, args?: Record<string, unknown>) => Promise<unknown>;
    };
  }
}

let cachedBaseUrl = "";
let cachedToken = "";
let initPromise: Promise<void> | null = null;

async function ensureConfig(): Promise<void> {
  if (cachedBaseUrl) return;
  if (initPromise) return initPromise;

  initPromise = (async () => {
    if (window.__GSTRECON_API_URL__) {
      cachedBaseUrl = window.__GSTRECON_API_URL__.replace(/\/+$/, "");
      cachedToken = window.__GSTRECON_AUTH_TOKEN__ || "";
      return;
    }
    if (window.__TAURI_INTERNALS__?.invoke) {
      try {
        const info = (await window.__TAURI_INTERNALS__.invoke("get_backend_info")) as TauriBackendInfo;
        if (info?.base_url) {
          cachedBaseUrl = info.base_url.replace(/\/+$/, "");
          cachedToken = info.token || "";
          return;
        }
      } catch {
        // Fallback to Vite proxy / localhost
      }
    }
    cachedBaseUrl = "/api/v1";
  })();

  return initPromise;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  await ensureConfig();
  const headers = new Headers(options.headers || {});
  if (cachedToken) {
    headers.set("X-GSTRecon-Token", cachedToken);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${cachedBaseUrl}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const json = await res.json();
      if (json?.detail) {
        detail = typeof json.detail === "string" ? json.detail : JSON.stringify(json.detail);
      }
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(detail, res.status);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

async function downloadBlob(path: string, options: RequestInit, fallbackFilename: string): Promise<void> {
  await ensureConfig();
  const headers = new Headers(options.headers || {});
  if (cachedToken) {
    headers.set("X-GSTRecon-Token", cachedToken);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${cachedBaseUrl}${path}`, { ...options, headers });
  if (!res.ok) {
    let detail = `Download failed (${res.status})`;
    try {
      const json = await res.json();
      if (json?.detail) detail = json.detail;
    } catch {
      // ignore
    }
    throw new ApiError(detail, res.status);
  }

  const disposition = res.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="?([^"]+)"?/i);
  const filename = match ? match[1] : fallbackFilename;

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const api = {
  async getInvoiceFileUrl(invoiceId: number): Promise<string> {
    await ensureConfig();
    const headers = new Headers();
    if (cachedToken) headers.set("X-GSTRecon-Token", cachedToken);
    const res = await fetch(`${cachedBaseUrl}/invoices/${invoiceId}/file`, { headers });
    if (!res.ok) throw new ApiError("Could not load invoice PDF preview.", res.status);
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  // Health & System
  health: () => request<{ status: string; app: string; version: string }>("/health"),
  systemInfo: () => request<SystemInfo>("/system/info"),
  createBackup: () => request<{ filename: string; size_bytes: number; file_count: number; created_at: string }>("/system/backup", { method: "POST" }),
  listBackups: () => request<BackupEntry[]>("/system/backups"),
  downloadBackup: (filename: string) => downloadBlob(`/system/backups/${encodeURIComponent(filename)}/download`, { method: "GET" }, filename),
  restoreBackup: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ restored: boolean; version: string; restored_files: number; safety_backup: string | null }>("/system/restore", { method: "POST", body: fd });
  },

  // Businesses
  listBusinesses: () => request<Business[]>("/businesses"),
  createBusiness: (payload: Partial<Business> & { business_name: string }) =>
    request<Business>("/businesses", { method: "POST", body: JSON.stringify(payload) }),
  updateBusiness: (id: number, payload: Partial<Business>) =>
    request<Business>(`/businesses/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
  deleteBusiness: (id: number) => request<void>(`/businesses/${id}`, { method: "DELETE" }),

  // Dashboard
  getDashboard: (businessId: number) => request<DashboardData>(`/dashboard/${businessId}`),

  // Invoices
  listInvoices: (businessId: number, params: { search?: string; status?: string; extraction_status?: string; category?: string } = {}) => {
    const qs = new URLSearchParams({ business_id: String(businessId) });
    if (params.search) qs.set("search", params.search);
    if (params.status && params.status !== "ALL") qs.set("status", params.status);
    if (params.extraction_status && params.extraction_status !== "ALL") qs.set("extraction_status", params.extraction_status);
    if (params.category && params.category !== "ALL") qs.set("category", params.category);
    return request<Invoice[]>(`/invoices?${qs.toString()}`);
  },
  getInvoice: (id: number) => request<Invoice>(`/invoices/${id}`),
  uploadInvoices: (businessId: number, files: File[], category = "Sales") => {
    const fd = new FormData();
    fd.append("business_id", String(businessId));
    fd.append("category", category);
    files.forEach((f) => fd.append("files", f));
    return request<InvoiceUploadResponse>("/invoices/upload", { method: "POST", body: fd });
  },
  updateInvoice: (id: number, payload: Record<string, unknown>) =>
    request<Invoice>(`/invoices/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
  reprocessInvoice: (id: number) =>
    request<{ job_id: number; status: string }>(`/invoices/${id}/reprocess`, { method: "POST" }),
  deleteInvoice: (id: number) => request<void>(`/invoices/${id}`, { method: "DELETE" }),

  // Statements
  listStatements: (businessId: number) => request<BankStatement[]>(`/statements?business_id=${businessId}`),
  uploadStatement: (businessId: number, file: File, bankName?: string, period?: string) => {
    const fd = new FormData();
    fd.append("business_id", String(businessId));
    if (bankName) fd.append("bank_name", bankName);
    if (period) fd.append("statement_period", period);
    fd.append("file", file);
    return request<StatementPreviewResponse>("/statements/upload", { method: "POST", body: fd });
  },
  previewStatement: (id: number) => request<StatementPreviewResponse>(`/statements/${id}/preview`),
  importStatement: (id: number, mapping: ColumnMapping) =>
    request<BankStatement>(`/statements/${id}/import`, { method: "POST", body: JSON.stringify(mapping) }),
  deleteStatement: (id: number) => request<void>(`/statements/${id}`, { method: "DELETE" }),

  // Transactions
  listTransactions: (businessId: number, params: { statement_id?: number; search?: string; type?: string; status?: string } = {}) => {
    const qs = new URLSearchParams({ business_id: String(businessId) });
    if (params.statement_id) qs.set("statement_id", String(params.statement_id));
    if (params.search) qs.set("search", params.search);
    if (params.type && params.type !== "ALL") qs.set("type", params.type);
    if (params.status && params.status !== "ALL") qs.set("status", params.status);
    return request<Transaction[]>(`/transactions?${qs.toString()}`);
  },

  // Reconciliation
  startReconciliation: (businessId: number, clearUnreviewed = true) =>
    request<Job>("/reconciliation/start", {
      method: "POST",
      body: JSON.stringify({ business_id: businessId, clear_unreviewed: clearUnreviewed }),
    }),
  listMatches: (businessId: number, params: { match_status?: string; review_status?: string } = {}) => {
    const qs = new URLSearchParams({ business_id: String(businessId) });
    if (params.match_status && params.match_status !== "ALL") qs.set("match_status", params.match_status);
    if (params.review_status && params.review_status !== "ALL") qs.set("review_status", params.review_status);
    return request<ReconciliationMatch[]>(`/reconciliation/results?${qs.toString()}`);
  },
  approveMatch: (id: number, notes?: string) =>
    request<ReconciliationMatch>(`/reconciliation/matches/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),
  rejectMatch: (id: number, notes?: string) =>
    request<ReconciliationMatch>(`/reconciliation/matches/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),
  manualMatch: (payload: { business_id: number; invoice_id: number; transaction_id: number; matched_amount?: string; notes?: string }) =>
    request<ReconciliationMatch>("/reconciliation/matches/manual", { method: "POST", body: JSON.stringify(payload) }),
  multiInvoiceAllocate: (payload: { business_id: number; transaction_id: number; allocations: { invoice_id: number; amount: string }[]; notes?: string }) =>
    request<ReconciliationMatch[]>("/reconciliation/allocations/multi-invoice", { method: "POST", body: JSON.stringify(payload) }),
  getRules: (businessId: number) => request<MatchingRule>(`/reconciliation/rules/${businessId}`),
  updateRules: (businessId: number, payload: Partial<MatchingRule>) =>
    request<MatchingRule>(`/reconciliation/rules/${businessId}`, { method: "PUT", body: JSON.stringify(payload) }),

  // Discrepancies
  listDiscrepancies: (businessId: number, params: { discrepancy_type?: string; resolution_status?: string; search?: string } = {}) => {
    const qs = new URLSearchParams({ business_id: String(businessId) });
    if (params.discrepancy_type && params.discrepancy_type !== "ALL") qs.set("discrepancy_type", params.discrepancy_type);
    if (params.resolution_status && params.resolution_status !== "ALL") qs.set("resolution_status", params.resolution_status);
    if (params.search) qs.set("search", params.search);
    return request<Discrepancy[]>(`/discrepancies?${qs.toString()}`);
  },
  updateDiscrepancy: (id: number, payload: { resolution_status?: string; resolution_notes?: string }) =>
    request<Discrepancy>(`/discrepancies/${id}`, { method: "PUT", body: JSON.stringify(payload) }),

  // Jobs
  listJobs: (businessId?: number) => {
    const qs = businessId ? `?business_id=${businessId}` : "";
    return request<Job[]>(`/jobs${qs}`);
  },
  cancelJob: (jobId: number) => request<Job>(`/jobs/${jobId}/cancel`, { method: "POST" }),
  retryJob: (jobId: number) => request<Job>(`/jobs/${jobId}/retry`, { method: "POST" }),

  // Reports
  reportSummary: (businessId: number, periodStart?: string, periodEnd?: string) => {
    const qs = new URLSearchParams({ business_id: String(businessId) });
    if (periodStart) qs.set("period_start", periodStart);
    if (periodEnd) qs.set("period_end", periodEnd);
    return request<Record<string, unknown>>(`/reports/summary?${qs.toString()}`);
  },
  exportReport: (format: "pdf" | "csv" | "excel", businessId: number, periodStart?: string, periodEnd?: string) => {
    const ext = format === "excel" ? "xlsx" : format;
    return downloadBlob(
      `/reports/export/${format}`,
      {
        method: "POST",
        body: JSON.stringify({
          business_id: businessId,
          period_start: periodStart || null,
          period_end: periodEnd || null,
        }),
      },
      `gstrecon_report.${ext}`,
    );
  },
  listReportHistory: (businessId: number) => request<ReportRecord[]>(`/reports/history?business_id=${businessId}`),
  downloadReport: (reportId: number, filename: string) =>
    downloadBlob(`/reports/${reportId}/download`, { method: "GET" }, filename),

  // Settings
  getSettings: () => request<AppSettings>("/settings"),
  updateSettings: (payload: Partial<AppSettings>) =>
    request<AppSettings>("/settings", { method: "PUT", body: JSON.stringify(payload) }),
  listAuditLogs: (businessId?: number) => {
    const qs = businessId ? `?business_id=${businessId}` : "";
    return request<AuditLog[]>(`/settings/audit-logs${qs}`);
  },
};
