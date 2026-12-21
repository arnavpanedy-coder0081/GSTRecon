export interface Business {
  id: number;
  business_name: string;
  gstin: string | null;
  email: string | null;
  phone: string | null;
  address: string | null;
  created_at: string;
  updated_at: string;
  invoice_count: number;
  transaction_count: number;
}

export interface Invoice {
  id: number;
  business_id: number;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  seller_name: string | null;
  buyer_name: string | null;
  seller_gstin: string | null;
  buyer_gstin: string | null;
  category: string | null;
  taxable_amount: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  total_amount: string;
  extraction_status: string;
  extraction_method: string | null;
  extraction_confidence: number;
  extraction_notes: string | null;
  original_filename: string;
  file_hash: string;
  is_duplicate_number: boolean;
  reconciliation_status: string;
  manually_edited: boolean;
  allocated_amount: string;
  remaining_amount: string;
  created_at: string;
  updated_at: string;
}

export interface InvoiceUploadResponse {
  job_id: number | null;
  accepted: number;
  duplicates: number;
  errors: number;
  items: { filename: string; status: string; invoice_id: number | null; message: string }[];
}

export interface BankStatement {
  id: number;
  business_id: number;
  bank_name: string | null;
  statement_name: string;
  statement_period: string | null;
  file_hash: string;
  detected_delimiter: string | null;
  detected_encoding: string | null;
  import_status: string;
  total_rows: number;
  imported_rows: number;
  duplicate_rows: number;
  invalid_rows: number;
  validation_errors: { row: number; error: string }[];
  imported_at: string;
}

export interface StatementPreviewResponse {
  statement_id: number;
  detected_delimiter: string;
  detected_encoding: string;
  columns: string[];
  suggested_mapping: Record<string, string | null>;
  sample_rows: Record<string, string>[];
  total_estimated_rows: number;
}

export interface ColumnMapping {
  transaction_date: string;
  description: string;
  reference_number?: string | null;
  debit_amount?: string | null;
  credit_amount?: string | null;
  amount?: string | null;
  type_column?: string | null;
  balance?: string | null;
  date_format?: string | null;
}

export interface Transaction {
  id: number;
  business_id: number;
  statement_id: number;
  transaction_date: string;
  description: string;
  reference_number: string | null;
  debit_amount: string;
  credit_amount: string;
  balance: string | null;
  transaction_hash: string;
  is_duplicate: boolean;
  reconciliation_status: string;
  allocated_amount: string;
  available_credit: string;
  created_at: string;
}

export interface MatchEvidence {
  amount_relation?: string;
  invoice_remaining?: string;
  invoice_total?: string;
  transaction_credit?: string;
  transaction_available?: string;
  amount_difference?: string;
  date_difference_days?: number | null;
  reference_similarity?: number;
  name_similarity?: number;
  matched_party_name?: string | null;
  gstin_matched?: boolean;
  score_breakdown?: Record<string, number>;
  reasons?: string[];
  warnings?: string[];
  remaining_after_allocation?: string;
}

export interface ReconciliationMatch {
  id: number;
  business_id: number;
  invoice_id: number | null;
  transaction_id: number | null;
  matched_amount: string;
  confidence_score: number;
  matching_method: string;
  match_status: string;
  review_status: string;
  evidence: MatchEvidence;
  notes: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  invoice_total: string | null;
  buyer_name: string | null;
  seller_name: string | null;
  transaction_date: string | null;
  transaction_description: string | null;
  transaction_reference: string | null;
  transaction_credit: string | null;
  created_at: string;
  updated_at: string;
}

export interface Discrepancy {
  id: number;
  business_id: number;
  invoice_id: number | null;
  transaction_id: number | null;
  discrepancy_type: string;
  expected_amount: string;
  actual_amount: string;
  difference_amount: string;
  description: string;
  evidence: MatchEvidence;
  resolution_status: string;
  resolution_notes: string | null;
  invoice_number: string | null;
  transaction_reference: string | null;
  transaction_description: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface MatchingRule {
  business_id: number;
  amount_tolerance: string;
  date_tolerance_days: number;
  min_confidence_probable: number;
  min_confidence_auto_approve: number;
  auto_approve_exact: boolean;
  enable_partial_matching: boolean;
  enable_fuzzy_name: boolean;
}

export interface Job {
  id: number;
  business_id: number | null;
  job_type: string;
  job_status: string;
  progress: number;
  total_items: number;
  processed_items: number;
  result: Record<string, unknown> | null;
  error_message: string | null;
  cancel_requested: boolean;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface DashboardData {
  business_id: number;
  kpis: {
    total_invoices: number;
    total_transactions: number;
    matched_invoices: number;
    unmatched_invoices: number;
    partial_payments: number;
    overpaid_invoices: number;
    pending_review_invoices: number;
    duplicate_transactions: number;
    duplicate_alerts: number;
    unmapped_credits: number;
    reconciliation_percentage: number;
    total_invoiced_amount: string;
    total_credit_amount: string;
    total_debit_amount: string;
    total_reconciled_amount: string;
    total_discrepancy_amount: string;
    open_discrepancies: number;
  };
  charts: {
    reconciliation_overview: { name: string; amount: number }[];
    monthly_summary: { month: string; credits: number; debits: number; invoiced: number; txn_count: number }[];
    matched_vs_unmatched: { name: string; value: number }[];
    discrepancy_distribution: { type: string; count: number }[];
  };
  recent_activity: {
    id: number;
    action: string;
    entity_type: string;
    entity_id: number | null;
    details: string | null;
    created_at: string;
  }[];
}

export interface ReportRecord {
  id: number;
  business_id: number;
  report_type: string;
  filename: string;
  period_start: string | null;
  period_end: string | null;
  created_at: string;
}

export interface AppSettings {
  currency: string;
  date_format: string;
  theme: "light" | "dark" | "system";
  privacy_mask_logs: boolean;
  auto_run_ocr: boolean;
  skip_duplicate_imports: boolean;
  storage_location: string;
}

export interface SystemInfo {
  app: string;
  version: string;
  platform: string;
  python_version: string;
  data_dir: string;
  db_path: string;
  db_size_bytes: number;
  ocr: { available: boolean; path: string | null; version: string | null; error?: string };
  auth_enabled: boolean;
  host: string;
  port: number;
}

export interface BackupEntry {
  filename: string;
  size_bytes: number;
  created_at: string;
}

export interface AuditLog {
  id: number;
  business_id: number | null;
  action: string;
  entity_type: string;
  entity_id: number | null;
  details: string | null;
  created_at: string;
}
