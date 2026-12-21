import { useEffect, useRef, useState } from "react";
import { Save, Database, Download, Upload, Shield, SlidersHorizontal } from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import type { AppSettings, AuditLog, BackupEntry, MatchingRule, SystemInfo } from "@/types";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Select,
  Switch,
} from "@/components/ui/primitives";
import { formatBytes, formatDateTime, humanizeStatus } from "@/utils/format";

export function SettingsPage() {
  const { activeBusiness, setThemeMode, refreshBusinesses } = useAppContext();
  const { notify } = useToast();
  const restoreInputRef = useRef<HTMLInputElement>(null);

  const [appSettings, setAppSettings] = useState<AppSettings | null>(null);
  const [rules, setRules] = useState<MatchingRule | null>(null);
  const [sysInfo, setSysInfo] = useState<SystemInfo | null>(null);
  const [backups, setBackups] = useState<BackupEntry[]>([]);
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [saving, setSaving] = useState(false);

  const loadAll = async () => {
    try {
      const [s, info, bk, audit] = await Promise.all([
        api.getSettings(),
        api.systemInfo(),
        api.listBackups(),
        api.listAuditLogs(activeBusiness?.id),
      ]);
      setAppSettings(s);
      setSysInfo(info);
      setBackups(bk);
      setLogs(audit.slice(0, 30));
      if (activeBusiness) {
        const r = await api.getRules(activeBusiness.id);
        setRules(r);
      } else {
        setRules(null);
      }
    } catch (err) {
      notify("error", "Could not load settings", err instanceof Error ? err.message : "");
    }
  };

  useEffect(() => {
    loadAll();
  }, [activeBusiness?.id]);

  const handleSaveSettings = async () => {
    if (!appSettings) return;
    setSaving(true);
    try {
      const updated = await api.updateSettings(appSettings);
      setAppSettings(updated);
      if (updated.theme === "dark" || updated.theme === "light") {
        setThemeMode(updated.theme);
      }
      notify("success", "Settings saved");
    } catch (err) {
      notify("error", "Save failed", err instanceof Error ? err.message : "");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveRules = async () => {
    if (!activeBusiness || !rules) return;
    setSaving(true);
    try {
      const updated = await api.updateRules(activeBusiness.id, rules);
      setRules(updated);
      notify("success", "Matching thresholds updated", activeBusiness.business_name);
    } catch (err) {
      notify("error", "Save failed", err instanceof Error ? err.message : "");
    } finally {
      setSaving(false);
    }
  };

  const handleBackup = async () => {
    try {
      const res = await api.createBackup();
      notify("success", "Backup created", `${res.filename} (${formatBytes(res.size_bytes)})`);
      loadAll();
    } catch (err) {
      notify("error", "Backup failed", err instanceof Error ? err.message : "");
    }
  };

  const handleRestore = async (file: File) => {
    try {
      const res = await api.restoreBackup(file);
      notify("success", "Backup restored", `Restored ${res.restored_files} file(s).`);
      await refreshBusinesses();
      loadAll();
    } catch (err) {
      notify("error", "Restore failed", err instanceof Error ? err.message : "");
    } finally {
      if (restoreInputRef.current) restoreInputRef.current.value = "";
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Settings &amp; Administration</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Configure preferences, matching rules, local storage diagnostics, encrypted-ready backups, and privacy controls.
        </p>
      </div>

      {/* General preferences */}
      {appSettings && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-primary" /> Application Preferences
            </CardTitle>
            <CardDescription>Default currency: INR (₹) · Default date format: DD-MM-YYYY</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="space-y-1">
                <Label>Currency</Label>
                <Select
                  value={appSettings.currency}
                  onChange={(e) => setAppSettings({ ...appSettings, currency: e.target.value })}
                >
                  <option value="INR">INR (₹)</option>
                  <option value="USD">USD ($)</option>
                  <option value="EUR">EUR (€)</option>
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Date Format</Label>
                <Select
                  value={appSettings.date_format}
                  onChange={(e) => setAppSettings({ ...appSettings, date_format: e.target.value })}
                >
                  <option value="DD-MM-YYYY">DD-MM-YYYY</option>
                  <option value="YYYY-MM-DD">YYYY-MM-DD</option>
                  <option value="DD/MM/YYYY">DD/MM/YYYY</option>
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Theme</Label>
                <Select
                  value={appSettings.theme}
                  onChange={(e) => setAppSettings({ ...appSettings, theme: e.target.value as AppSettings["theme"] })}
                >
                  <option value="light">Light</option>
                  <option value="dark">Dark</option>
                </Select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
              <Switch
                checked={appSettings.auto_run_ocr}
                onChange={(v) => setAppSettings({ ...appSettings, auto_run_ocr: v })}
                label="Auto-run OCR on scanned PDFs"
              />
              <Switch
                checked={appSettings.skip_duplicate_imports}
                onChange={(v) => setAppSettings({ ...appSettings, skip_duplicate_imports: v })}
                label="Flag/skip duplicate imports"
              />
              <Switch
                checked={appSettings.privacy_mask_logs}
                onChange={(v) => setAppSettings({ ...appSettings, privacy_mask_logs: v })}
                label="Mask sensitive data in logs"
              />
            </div>

            <div className="flex justify-end">
              <Button size="sm" onClick={handleSaveSettings} disabled={saving}>
                <Save className="h-3.5 w-3.5" /> Save Preferences
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Matching Rules */}
      {rules && activeBusiness && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <SlidersHorizontal className="h-4 w-4 text-primary" /> Reconciliation Matching Rules ({activeBusiness.business_name})
            </CardTitle>
            <CardDescription>Tune tolerances and confidence thresholds for automated candidate generation.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
              <div className="space-y-1">
                <Label>Amount Tolerance (₹)</Label>
                <Input
                  type="number"
                  step="0.01"
                  value={rules.amount_tolerance}
                  onChange={(e) => setRules({ ...rules, amount_tolerance: e.target.value })}
                />
              </div>
              <div className="space-y-1">
                <Label>Date Tolerance (Days)</Label>
                <Input
                  type="number"
                  value={rules.date_tolerance_days}
                  onChange={(e) => setRules({ ...rules, date_tolerance_days: Number(e.target.value) })}
                />
              </div>
              <div className="space-y-1">
                <Label>Min Probable Score (%)</Label>
                <Input
                  type="number"
                  value={rules.min_confidence_probable}
                  onChange={(e) => setRules({ ...rules, min_confidence_probable: Number(e.target.value) })}
                />
              </div>
              <div className="space-y-1">
                <Label>Auto-Approve Score (%)</Label>
                <Input
                  type="number"
                  value={rules.min_confidence_auto_approve}
                  onChange={(e) => setRules({ ...rules, min_confidence_auto_approve: Number(e.target.value) })}
                />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-1">
              <Switch
                checked={rules.enable_partial_matching}
                onChange={(v) => setRules({ ...rules, enable_partial_matching: v })}
                label="Enable partial payment matching"
              />
              <Switch
                checked={rules.enable_fuzzy_name}
                onChange={(v) => setRules({ ...rules, enable_fuzzy_name: v })}
                label="Enable fuzzy party name matching"
              />
              <Switch
                checked={rules.auto_approve_exact}
                onChange={(v) => setRules({ ...rules, auto_approve_exact: v })}
                label="Auto-approve high-score exact matches"
              />
            </div>
            <div className="flex justify-end">
              <Button size="sm" onClick={handleSaveRules} disabled={saving}>
                <Save className="h-3.5 w-3.5" /> Save Matching Rules
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Backup & Restore */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Database className="h-4 w-4 text-primary" /> Local Storage, Backup &amp; Restore
          </CardTitle>
          <CardDescription>
            SHA-256 verified ZIP archives of your SQLite database, invoices, bank statements, and reports.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {sysInfo && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs rounded-md border bg-muted/30 p-3">
              <div><span className="text-muted-foreground">Data Directory:</span> <span className="font-mono break-all">{sysInfo.data_dir}</span></div>
              <div><span className="text-muted-foreground">Database Size:</span> {formatBytes(sysInfo.db_size_bytes)}</div>
              <div>
                <span className="text-muted-foreground">Tesseract OCR:</span>{" "}
                {sysInfo.ocr.available ? (
                  <Badge tone="success">Available ({sysInfo.ocr.version || "detected"})</Badge>
                ) : (
                  <Badge tone="warning">Not Installed (Manual review fallback)</Badge>
                )}
              </div>
              <div>
                <span className="text-muted-foreground">Local API Binding:</span>{" "}
                <span className="font-mono">{sysInfo.host}:{sysInfo.port}</span>
                {sysInfo.auth_enabled && <Badge tone="success" className="ml-2">Token Auth</Badge>}
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={handleBackup}>
              <Download className="h-3.5 w-3.5" /> Create Backup Now
            </Button>
            <Button size="sm" variant="outline" onClick={() => restoreInputRef.current?.click()}>
              <Upload className="h-3.5 w-3.5" /> Restore From Backup ZIP
            </Button>
            <input
              ref={restoreInputRef}
              type="file"
              accept=".zip,application/zip"
              className="hidden"
              onChange={(e) => e.target.files?.[0] && handleRestore(e.target.files[0])}
            />
          </div>

          {backups.length > 0 && (
            <div className="border rounded-md divide-y text-xs">
              {backups.map((b) => (
                <div key={b.filename} className="flex items-center justify-between px-3 py-2">
                  <div>
                    <span className="font-mono">{b.filename}</span>
                    <span className="text-muted-foreground ml-2">{formatBytes(b.size_bytes)} · {formatDateTime(b.created_at)}</span>
                  </div>
                  <Button size="sm" variant="ghost" onClick={() => api.downloadBackup(b.filename)}>
                    <Download className="h-3.5 w-3.5" /> Download
                  </Button>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Activity log */}
      <Card>
        <CardHeader>
          <CardTitle>Application Activity Log</CardTitle>
          <CardDescription>Auditable history of local operations (sensitive fields masked)</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="divide-y max-h-64 overflow-y-auto text-xs">
            {logs.length === 0 ? (
              <p className="text-muted-foreground py-3">No audit entries yet.</p>
            ) : (
              logs.map((l) => (
                <div key={l.id} className="py-2 flex items-start justify-between gap-3">
                  <div>
                    <span className="font-medium">{humanizeStatus(l.action)}</span>
                    {l.details && <span className="text-muted-foreground ml-2">{l.details}</span>}
                  </div>
                  <span className="text-muted-foreground tabular-nums whitespace-nowrap">
                    {formatDateTime(l.created_at)}
                  </span>
                </div>
              ))
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
