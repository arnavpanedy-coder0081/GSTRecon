import { useState } from "react";
import { Building2, Plus, Pencil, Trash2, Check } from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import type { Business } from "@/types";
import {
  Badge,
  Button,
  Card,
  CardContent,
  Dialog,
  EmptyState,
  Input,
  Label,
  Textarea,
} from "@/components/ui/primitives";
import { ConfirmDialog } from "@/components/ConfirmDialog";

const EMPTY_FORM = {
  business_name: "",
  gstin: "",
  email: "",
  phone: "",
  address: "",
};

export function BusinessesPage() {
  const { businesses, activeBusiness, setActiveBusinessId, refreshBusinesses } = useAppContext();
  const { notify } = useToast();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Business | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Business | null>(null);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setDialogOpen(true);
  };

  const openEdit = (b: Business) => {
    setEditing(b);
    setForm({
      business_name: b.business_name,
      gstin: b.gstin || "",
      email: b.email || "",
      phone: b.phone || "",
      address: b.address || "",
    });
    setDialogOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        business_name: form.business_name.trim(),
        gstin: form.gstin.trim() || null,
        email: form.email.trim() || null,
        phone: form.phone.trim() || null,
        address: form.address.trim() || null,
      };
      if (editing) {
        await api.updateBusiness(editing.id, payload);
        notify("success", "Business updated", payload.business_name);
      } else {
        const created = await api.createBusiness(payload);
        setActiveBusinessId(created.id);
        notify("success", "Business created", created.business_name);
      }
      await refreshBusinesses();
      setDialogOpen(false);
    } catch (err) {
      notify("error", "Could not save business", err instanceof Error ? err.message : "Validation failed.");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteBusiness(deleteTarget.id);
      notify("success", "Business deleted", `${deleteTarget.business_name} and its local records were removed.`);
      setDeleteTarget(null);
      await refreshBusinesses();
    } catch (err) {
      notify("error", "Delete failed", err instanceof Error ? err.message : "Could not delete business.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Business Profiles</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Maintain strictly isolated invoices, statements, reconciliation history, and reports per business.
          </p>
        </div>
        <Button onClick={openCreate}>
          <Plus className="h-4 w-4" /> Add Business
        </Button>
      </div>

      {businesses.length === 0 ? (
        <EmptyState
          icon={<Building2 className="h-5 w-5" />}
          title="No business profiles yet"
          description="Create your first business profile with its GSTIN to keep financial records separated and traceable."
          action={<Button onClick={openCreate}>Add Business</Button>}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {businesses.map((b) => {
            const isActive = activeBusiness?.id === b.id;
            return (
              <Card key={b.id} className={isActive ? "border-primary ring-1 ring-primary/20" : ""}>
                <CardContent className="p-5 flex flex-col h-full justify-between gap-4">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h3 className="font-semibold text-sm text-foreground truncate">{b.business_name}</h3>
                        <p className="text-xs font-mono text-muted-foreground mt-0.5">
                          {b.gstin || "No GSTIN provided"}
                        </p>
                      </div>
                      {isActive && <Badge tone="info">Active</Badge>}
                    </div>
                    <div className="mt-3 space-y-1 text-xs text-muted-foreground">
                      {b.email && <div className="truncate">{b.email}</div>}
                      {b.phone && <div>{b.phone}</div>}
                      {b.address && <div className="line-clamp-2">{b.address}</div>}
                    </div>
                    <div className="mt-4 pt-3 border-t flex items-center gap-4 text-xs">
                      <span>
                        <strong className="tabular-nums">{b.invoice_count}</strong> invoices
                      </span>
                      <span>
                        <strong className="tabular-nums">{b.transaction_count}</strong> transactions
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2">
                    <Button
                      size="sm"
                      variant={isActive ? "secondary" : "default"}
                      onClick={() => setActiveBusinessId(b.id)}
                      disabled={isActive}
                    >
                      {isActive ? (
                        <>
                          <Check className="h-3.5 w-3.5" /> Selected
                        </>
                      ) : (
                        "Switch To"
                      )}
                    </Button>
                    <div className="flex items-center gap-1">
                      <Button size="icon" variant="ghost" aria-label="Edit business" onClick={() => openEdit(b)}>
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label="Delete business"
                        onClick={() => setDeleteTarget(b)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-red-500" />
                      </Button>
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <Dialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        title={editing ? "Edit Business Profile" : "Create Business Profile"}
        description="GSTIN is optional, but when provided must be a valid 15-character Indian GSTIN."
      >
        <form onSubmit={handleSave} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="biz-name">Business Name *</Label>
            <Input
              id="biz-name"
              required
              value={form.business_name}
              onChange={(e) => setForm({ ...form, business_name: e.target.value })}
              placeholder="e.g. Apex Cloud Solutions Pvt Ltd"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="biz-gstin">GSTIN</Label>
            <Input
              id="biz-gstin"
              value={form.gstin}
              onChange={(e) => setForm({ ...form, gstin: e.target.value.toUpperCase() })}
              placeholder="27AAPFU0939F1ZV"
              maxLength={15}
              className="font-mono uppercase"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="biz-email">Email</Label>
              <Input
                id="biz-email"
                type="email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="accounts@company.in"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="biz-phone">Phone</Label>
              <Input
                id="biz-phone"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                placeholder="+91 98765 43210"
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="biz-address">Registered Address</Label>
            <Textarea
              id="biz-address"
              value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
              placeholder="Street, City, State, PIN"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Saving..." : editing ? "Save Changes" : "Create Business"}
            </Button>
          </div>
        </form>
      </Dialog>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Business Profile?"
        message={`This will permanently delete "${deleteTarget?.business_name}" along with all associated invoices, bank statements, transactions, reconciliation matches, and reports.`}
        confirmLabel="Delete Permanently"
        destructive
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
