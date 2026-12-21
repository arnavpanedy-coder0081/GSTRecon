import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { formatDateDDMMYYYY, formatINR, humanizeStatus, statusBadgeTone } from "@/utils/format";
import { App } from "@/App";

describe("format utilities", () => {
  it("formats INR values with Indian grouping", () => {
    expect(formatINR("123456.78")).toBe("₹1,23,456.78");
    expect(formatINR("-5000.5")).toBe("-₹5,000.50");
    expect(formatINR(null)).toBe("₹0.00");
  });

  it("formats ISO dates as DD-MM-YYYY", () => {
    expect(formatDateDDMMYYYY("2026-04-05")).toBe("05-04-2026");
    expect(formatDateDDMMYYYY("2026-12-20T10:30:00Z")).toBe("20-12-2026");
    expect(formatDateDDMMYYYY(null)).toBe("—");
  });

  it("maps statuses to consistent tones and labels", () => {
    expect(humanizeStatus("PARTIAL_PAYMENT")).toBe("Partial Payment");
    expect(statusBadgeTone("EXACT_MATCH")).toBe("success");
    expect(statusBadgeTone("PARTIAL_PAYMENT")).toBe("warning");
    expect(statusBadgeTone("DUPLICATE_PAYMENT")).toBe("danger");
  });
});

describe("App shell rendering", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/health")) {
          return new Response(JSON.stringify({ status: "ok", app: "GSTRecon", version: "1.0.0" }), { status: 200 });
        }
        return new Response(JSON.stringify([]), { status: 200 });
      }),
    );
  });

  it("renders sidebar navigation and welcome state when no business exists", async () => {
    render(<App />);
    expect(screen.getByText("GSTRecon")).toBeInTheDocument();
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
    expect(screen.getByText("Invoices")).toBeInTheDocument();
    expect(screen.getByText("Reconciliation")).toBeInTheDocument();
    expect(screen.getByText("Reports")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("Welcome to GSTRecon")).toBeInTheDocument();
    });
  });
});
