import { HashRouter, Route, Routes } from "react-router-dom";
import { AppProvider } from "@/hooks/useAppContext";
import { ToastProvider } from "@/hooks/useToast";
import { AppLayout } from "@/layouts/AppLayout";
import { DashboardPage } from "@/pages/DashboardPage";
import { BusinessesPage } from "@/pages/BusinessesPage";
import { InvoicesPage } from "@/pages/InvoicesPage";
import { InvoiceDetailPage } from "@/pages/InvoiceDetailPage";
import { BankStatementsPage } from "@/pages/BankStatementsPage";
import { TransactionsPage } from "@/pages/TransactionsPage";
import { ReconciliationPage } from "@/pages/ReconciliationPage";
import { DiscrepanciesPage } from "@/pages/DiscrepanciesPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { SettingsPage } from "@/pages/SettingsPage";

export function App() {
  return (
    <ToastProvider>
      <AppProvider>
        <HashRouter>
          <AppLayout>
            <Routes>
              <Route path="/" element={<DashboardPage />} />
              <Route path="/businesses" element={<BusinessesPage />} />
              <Route path="/invoices" element={<InvoicesPage />} />
              <Route path="/invoices/:id" element={<InvoiceDetailPage />} />
              <Route path="/statements" element={<BankStatementsPage />} />
              <Route path="/transactions" element={<TransactionsPage />} />
              <Route path="/reconciliation" element={<ReconciliationPage />} />
              <Route path="/discrepancies" element={<DiscrepanciesPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Routes>
          </AppLayout>
        </HashRouter>
      </AppProvider>
    </ToastProvider>
  );
}

export default App;
