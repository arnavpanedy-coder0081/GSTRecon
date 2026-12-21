/** Formatting utilities defaulting to INR (₹) and DD-MM-YYYY per PRD. */

export function toNumber(value: string | number | null | undefined): number {
  if (value === null || value === undefined || value === "") return 0;
  const n = typeof value === "number" ? value : Number(String(value).replace(/,/g, ""));
  return Number.isFinite(n) ? n : 0;
}

export function formatINR(value: string | number | null | undefined, includeSymbol = true): string {
  const num = toNumber(value);
  const formatted = new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Math.abs(num));
  const sign = num < 0 ? "-" : "";
  return includeSymbol ? `${sign}₹${formatted}` : `${sign}${formatted}`;
}

export function formatDateDDMMYYYY(isoDate: string | null | undefined): string {
  if (!isoDate) return "—";
  const part = isoDate.split("T")[0];
  const segments = part.split("-");
  if (segments.length === 3 && segments[0].length === 4) {
    return `${segments[2]}-${segments[1]}-${segments[0]}`;
  }
  return isoDate;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const day = String(d.getDate()).padStart(2, "0");
  const mon = String(d.getMonth() + 1).padStart(2, "0");
  const yr = d.getFullYear();
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${day}-${mon}-${yr} ${hh}:${mm}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function humanizeStatus(status: string | null | undefined): string {
  if (!status) return "—";
  return status
    .replace(/_/g, " ")
    .toLowerCase()
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function statusBadgeTone(status: string): "success" | "warning" | "danger" | "info" | "neutral" {
  switch (status) {
    case "MATCHED":
    case "EXACT_MATCH":
    case "APPROVED":
    case "EXTRACTED":
    case "VERIFIED":
    case "RESOLVED":
    case "IMPORTED":
    case "COMPLETED":
    case "MANUAL_MATCH":
      return "success";
    case "STRONG_CANDIDATE":
    case "PENDING_REVIEW":
    case "PENDING":
    case "PARTIAL_PAYMENT":
    case "PARTIAL_CANDIDATE":
    case "PARTIALLY_ALLOCATED":
    case "IN_REVIEW":
    case "NEEDS_MANUAL_REVIEW":
    case "REQUIRES_MANUAL_REVIEW":
    case "RUNNING":
    case "PROCESSING":
      return "warning";
    case "OVERPAID":
    case "OVERPAYMENT":
    case "OVERPAYMENT_CANDIDATE":
    case "DUPLICATE":
    case "DUPLICATE_ALERT":
    case "DUPLICATE_PAYMENT":
    case "DUPLICATE_INVOICE":
    case "DUPLICATE_TRANSACTION":
    case "FAILED":
    case "REJECTED":
      return "danger";
    case "QUEUED":
    case "AWAITING_MAPPING":
      return "info";
    default:
      return "neutral";
  }
}
