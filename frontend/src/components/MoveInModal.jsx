import { useEffect, useState } from "react";
import { get, post } from "../api";
import { inr, oneYearTerm, todayIso } from "../format";
import { Button, Modal, Notice, SelectField, Spinner, TextField } from "./ui";

/** Assign a tenant to a unit. Pass `unit` or `tenant` when one side is already known. */
export default function MoveInModal({ unit, tenant, onClose, onDone }) {
  const [units, setUnits] = useState(unit ? [unit] : null);
  const [tenants, setTenants] = useState(tenant ? [tenant] : null);
  const [loadError, setLoadError] = useState("");
  const [f, setF] = useState({
    unit_id: unit?.id ?? "", tenant_id: tenant?.id ?? "", move_in_date: todayIso(), end_date: oneYearTerm(todayIso()),
    monthly_rent: unit?.monthly_rent ?? "", security_deposit: unit?.security_deposit ?? "",
    deposit_received: true, deposit_amount: unit?.security_deposit ?? "",
    rent_due_day: 5, notice_period_days: 30, escalation_percent: 0, late_fee_per_day: 0, grace_days: 0, notes: "",
  });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const jobs = [];
    if (!unit) jobs.push(get("/api/units?status=available&per_page=100").then((d) => setUnits(d.items)));
    if (!tenant) jobs.push(get("/api/tenants?per_page=100").then((d) => setTenants(d.items)));
    Promise.all(jobs).catch((e) => setLoadError(e.message));
  }, [unit, tenant]);

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const pickUnit = (e) => {
    const u = units.find((x) => String(x.id) === e.target.value);
    setF({ ...f, unit_id: e.target.value, monthly_rent: u?.monthly_rent ?? "", security_deposit: u?.security_deposit ?? "",
           deposit_amount: u?.security_deposit ?? "" });
  };
  const setMoveIn = (e) => setF({ ...f, move_in_date: e.target.value, end_date: e.target.value ? oneYearTerm(e.target.value) : f.end_date });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError(""); setErrors({});
    try {
      const d = await post("/api/tenancies", {
        unit_id: Number(f.unit_id), tenant_id: Number(f.tenant_id), move_in_date: f.move_in_date,
        deposit_received: f.deposit_received ? f.deposit_amount || "0" : "0",
        agreement: {
          end_date: f.end_date, monthly_rent: f.monthly_rent, security_deposit: f.security_deposit || "0",
          rent_due_day: Number(f.rent_due_day), notice_period_days: Number(f.notice_period_days),
          escalation_percent: f.escalation_percent || "0", late_fee_per_day: f.late_fee_per_day || "0",
          grace_days: Number(f.grace_days), notes: f.notes || null,
        },
      });
      onDone(d.tenancy);
    } catch (err) {
      setErrors(err.fields || {});
      setError(Object.keys(err.fields || {}).length ? "Please correct the highlighted fields." : err.message);
    } finally { setBusy(false); }
  };

  const ag = errors.agreement || {};
  const ready = units && tenants;

  return (
    <Modal title="Move in a tenant" onClose={onClose}>
      {loadError && <Notice>{loadError}</Notice>}
      {!ready && !loadError && <Spinner />}
      {ready && (
        <form onSubmit={submit} className="space-y-4">
          {error && <Notice>{error}</Notice>}
          {units.length === 0 && <Notice tone="info">No unit is available. Add a unit or end a current tenancy first.</Notice>}
          {tenants.length === 0 && <Notice tone="info">Add a tenant first, then come back here.</Notice>}
          <div className="grid gap-4 sm:grid-cols-2">
            {unit
              ? <TextField label="Unit" value={unit.label} disabled readOnly />
              : <SelectField label="Unit" required value={f.unit_id} onChange={pickUnit} error={errors.unit_id}>
                  <option value="">Choose an available unit</option>
                  {units.map((u) => <option key={u.id} value={u.id}>{u.property_name} · {u.label} ({inr(u.monthly_rent)})</option>)}
                </SelectField>}
            {tenant
              ? <TextField label="Tenant" value={tenant.full_name} disabled readOnly />
              : <SelectField label="Tenant" required value={f.tenant_id} onChange={set("tenant_id")} error={errors.tenant_id}>
                  <option value="">Choose a tenant</option>
                  {tenants.map((t) => <option key={t.id} value={t.id}>{t.full_name} · {t.phone}</option>)}
                </SelectField>}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label="Move-in date" type="date" required value={f.move_in_date} onChange={setMoveIn} error={errors.move_in_date}
              hint="Past dates are fine when you are recording an existing tenant." />
            <TextField label="Agreement ends on" type="date" required value={f.end_date} onChange={set("end_date")} error={ag.end_date} />
            <TextField label="Monthly rent (₹)" type="number" min="0" step="0.01" required value={f.monthly_rent} onChange={set("monthly_rent")} error={ag.monthly_rent} />
            <TextField label="Security deposit (₹)" type="number" min="0" step="0.01" value={f.security_deposit} onChange={set("security_deposit")} error={ag.security_deposit} />
          </div>
          <div className="rounded-md border border-line p-3">
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" className="h-4 w-4 accent-pine" checked={f.deposit_received}
                onChange={(e) => setF({ ...f, deposit_received: e.target.checked })} /> Deposit already received
            </label>
            {f.deposit_received && (
              <div className="mt-3 max-w-xs">
                <TextField label="Amount received (₹)" type="number" min="0" step="0.01" value={f.deposit_amount}
                  onChange={set("deposit_amount")} error={errors.deposit_received} />
              </div>
            )}
          </div>
          <details className="rounded-md border border-line p-3">
            <summary className="cursor-pointer text-sm font-semibold">Other agreement terms</summary>
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              <TextField label="Rent due on day" type="number" min="1" max="28" value={f.rent_due_day} onChange={set("rent_due_day")} error={ag.rent_due_day} hint="1 to 28" />
              <TextField label="Notice period (days)" type="number" min="0" value={f.notice_period_days} onChange={set("notice_period_days")} error={ag.notice_period_days} />
              <TextField label="Yearly rent increase (%)" type="number" min="0" max="100" step="0.01" value={f.escalation_percent} onChange={set("escalation_percent")} error={ag.escalation_percent} />
              <TextField label="Grace days after due date" type="number" min="0" max="30" value={f.grace_days} onChange={set("grace_days")} error={ag.grace_days} />
              <TextField label="Late fee per day (₹)" type="number" min="0" step="0.01" value={f.late_fee_per_day} onChange={set("late_fee_per_day")} error={ag.late_fee_per_day} />
            </div>
            <div className="mt-4"><TextField label="Notes" value={f.notes} onChange={set("notes")} error={ag.notes} placeholder="Pets, parking, special terms" /></div>
          </details>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
            <Button busy={busy} disabled={!units.length || !tenants.length}>Move in</Button>
          </div>
        </form>
      )}
    </Modal>
  );
}
