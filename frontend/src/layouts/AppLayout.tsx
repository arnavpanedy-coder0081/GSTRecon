import React from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  LayoutDashboard,
  Building2,
  FileText,
  Landmark,
  ArrowLeftRight,
  GitCompareArrows,
  AlertTriangle,
  FileBarChart2,
  Settings,
  Sun,
  Moon,
  ShieldCheck,
  WifiOff,
} from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { JobMonitor } from "@/components/JobMonitor";
import { Select } from "@/components/ui/primitives";
import { cn } from "@/utils/cn";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/businesses", label: "Businesses", icon: Building2 },
  { to: "/invoices", label: "Invoices", icon: FileText },
  { to: "/statements", label: "Bank Statements", icon: Landmark },
  { to: "/transactions", label: "Transactions", icon: ArrowLeftRight },
  { to: "/reconciliation", label: "Reconciliation", icon: GitCompareArrows },
  { to: "/discrepancies", label: "Discrepancies", icon: AlertTriangle },
  { to: "/reports", label: "Reports", icon: FileBarChart2 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppLayout({ children }: { children: React.ReactNode }) {
  const {
    businesses,
    activeBusiness,
    setActiveBusinessId,
    theme,
    toggleTheme,
    backendConnected,
    appVersion,
  } = useAppContext();
  const navigate = useNavigate();

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-background">
      {/* Sidebar */}
      <aside className="w-60 shrink-0 border-r bg-card flex flex-col">
        <div className="h-14 px-4 flex items-center gap-2.5 border-b">
          <div className="h-8 w-8 rounded-lg bg-primary flex items-center justify-center text-primary-foreground font-bold text-sm">
            GR
          </div>
          <div className="min-w-0">
            <div className="text-sm font-bold tracking-tight text-foreground leading-none">GSTRecon</div>
            <div className="text-[10px] text-muted-foreground mt-0.5">v{appVersion} · Offline-First</div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-0.5">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-primary/10 text-primary"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground",
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="truncate">{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t text-[11px] text-muted-foreground flex items-center gap-2">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
          <span className="truncate">Local encrypted-ready storage</span>
        </div>
      </aside>

      {/* Main area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="h-14 shrink-0 border-b bg-card px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <span className="text-xs font-medium text-muted-foreground hidden sm:inline">Active Business:</span>
            {businesses.length > 0 ? (
              <Select
                aria-label="Active Business"
                className="w-64 h-8 text-xs font-medium"
                value={activeBusiness?.id ?? ""}
                onChange={(e) => setActiveBusinessId(Number(e.target.value))}
              >
                {businesses.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.business_name} {b.gstin ? `(${b.gstin})` : ""}
                  </option>
                ))}
              </Select>
            ) : (
              <button
                onClick={() => navigate("/businesses")}
                className="text-xs font-medium text-primary hover:underline"
              >
                + Create your first business profile
              </button>
            )}
          </div>

          <div className="flex items-center gap-3">
            {!backendConnected && (
              <div className="flex items-center gap-1.5 text-xs text-red-600 dark:text-red-400 font-medium">
                <WifiOff className="h-3.5 w-3.5" />
                <span>Local backend unreachable</span>
              </div>
            )}
            <button
              onClick={toggleTheme}
              aria-label="Toggle light/dark theme"
              className="h-8 w-8 rounded-md border flex items-center justify-center text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        <JobMonitor />

        <main className="flex-1 overflow-y-auto p-6">{children}</main>
      </div>
    </div>
  );
}
