import { useState } from "react";
import { get, post } from "../api";
import { METHOD_LABELS, fmtDate, inr, todayIso } from "../format";
import { Button, Modal, Notice, SelectField, TextField } from "./ui";

/** Records money received. `charges` (optional) lets the owner pick which charge the money settles first. */
export default function RecordPaymentModal({ tenancyId: initialTenancy = null, tenancies = null, charges = [], defaultAmount = "", defaultChargeId = "", onClose, onDone }) {
  const [tenancyId, setTenancyId] = useState(initialTenancy ?? "");
  const [open, setOpen] = useState(charges.filter((c) => c.outstanding > 0));
  const [f, setF] = useState({
    amount: defaultAmount, paid_on: todayIso(), method: "upi", reference: "", charge_id: defaultChargeId,
  });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  // when a tenancy is chosen from the list, load its open charges
  const pickTenancy = async (e) => {
    setTenancyId(e.target.value);
    setF({ ...f, charge_id: "" });
    const d = await get(`/api/tenancies/${e.target.value}/ledger`);
    setOpen(d.charges.filter((c) => !c.is_void && c.outstanding > 0));
  };

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError(""); setErrors({});
    try {
      if (!tenancyId) throw new Error("Choose a tenancy first.");
      const d = await post("/api/payments", {
        tenancy_id: Number(tenancyId), amount: f.amount, paid_on: f.paid_on, method: f.method,
        reference: f.reference || null, charge_id: f.charge_id ? Number(f.charge_id) : null,
      });
      onDone(d.payment);
    } catch (err) {
      setErrors(err.fields || {});
      setError(Object.keys(err.fields || {}).length ? "Please correct the highlighted fields." : err.message);
    } finally { setBusy(false); }
  };

  return (
    <Modal title="Record a payment" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        {tenancies && (
          <SelectField label="Tenant and unit" required value={tenancyId} onChange={pickTenancy} error={errors.tenancy_id}>
            <option value="">Choose a tenancy</option>
            {tenancies.map((t) => <option key={t.id} value={t.id}>{t.tenant_name} · {t.unit_label} · {t.property_name}</option>)}
          </SelectField>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Amount received (₹)" type="number" min="0.01" step="0.01" required value={f.amount} onChange={set("amount")} error={errors.amount} />
          <TextField label="Date received" type="date" required value={f.paid_on} max={todayIso()} onChange={set("paid_on")} error={errors.paid_on} />
          <SelectField label="Method" value={f.method} onChange={set("method")} error={errors.method}>
            {Object.entries(METHOD_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </SelectField>
          <TextField label="Reference (optional)" value={f.reference} onChange={set("reference")} error={errors.reference}
            placeholder="UPI ID, cheque no." />
        </div>
        {open.length > 0 && (
          <SelectField label="Apply first to" value={f.charge_id} onChange={set("charge_id")} error={errors.charge_id}
            hint="Leave as oldest first, or choose a specific month. Any leftover amount is kept as credit.">
            <option value="">Oldest unpaid charge first</option>
            {open.map((c) => <option key={c.id} value={c.id}>{c.description} · due {fmtDate(c.due_date)} · {inr(c.outstanding)} left</option>)}
          </SelectField>
        )}
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy}>Record payment</Button>
        </div>
      </form>
    </Modal>
  );
}
