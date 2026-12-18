import { useCallback, useEffect, useState } from "react";
import { get, post } from "../api";
import { Button, Modal, Notice, TextField } from "./ui";
import { DEPOSIT_KIND, DEPOSIT_STATUS, fmtDate, inr } from "../format";

/** Owner-side deposit ledger for a tenancy. Every movement is shown; nothing is edited or deleted. */
export default function DepositPanel({ tenancyId, ended, onChanged }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState(null); // {kind, title, path, fields}
  const load = useCallback(() => get(`/api/tenancies/${tenancyId}/deposit`).then(setData).catch((e) => setError(e.message)), [tenancyId]);
  useEffect(() => { load(); }, [load]);

  const resolve = async (tx, decision) => {
    setError("");
    try { await post(`/api/deposit-transactions/${tx.id}/resolve`, { decision }); await load(); onChanged?.(); }
    catch (e) { setError(e.message); }
  };

  if (!data) return error ? <Notice>{error}</Notice> : <p className="text-sm text-muted">Loading deposit…</p>;
  const s = data.summary;

  return (
    <section className="surface p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold">Security deposit</h2>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setForm({ kind: "received", title: "Add to deposit", path: "received", fields: "amount" })}>Add received</Button>
          {ended && <Button variant="secondary" onClick={() => setForm({ kind: "deduction", title: "Propose a deduction", path: "deductions", fields: "amount" })}>Propose deduction</Button>}
          {ended && s.outstanding_rent > 0 && <Button variant="secondary" onClick={async () => { await post(`/api/tenancies/${tenancyId}/deposit/outstanding-rent`); load(); }}>Deduct unpaid rent</Button>}
          {s.can_refund && <Button onClick={() => setForm({ kind: "refund", title: "Refund deposit", path: "refund", fields: "amount" })}>Refund</Button>}
        </div>
      </div>
      {error && <div className="mb-3"><Notice>{error}</Notice></div>}
      <dl className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[["Received", s.received], ["Held now", s.held], ["Pending deductions", s.pending_deductions], ["Refunded", s.refunded]].map(([l, v]) => (
          <div key={l} className="rounded-md bg-slate-soft/60 p-3"><dt className="text-xs text-muted">{l}</dt><dd className="num mt-0.5 font-bold">{inr(v)}</dd></div>
        ))}
      </dl>
      {ended && (
        <p className="mb-4 text-sm">
          Suggested refund: <span className="num font-bold">{inr(s.suggested_refund)}</span>
          {s.pending_deductions > 0 && <span className="text-muted"> · resolve the pending deductions before refunding</span>}
        </p>
      )}
      {data.transactions.length === 0 ? <p className="text-sm text-muted">No deposit movements yet.</p> : (
        <ul className="divide-y divide-line rounded-md border border-line">
          {data.transactions.map((t) => (
            <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm">
              <div>
                <p className="font-semibold">{DEPOSIT_KIND[t.kind]} · <span className="num">{inr(t.amount)}</span>
                  <span className={`ml-2 rounded px-1.5 py-0.5 text-xs ${t.status === "proposed" || t.status === "disputed" ? "bg-amber-soft text-amber" : "bg-slate-soft text-muted"}`}>{DEPOSIT_STATUS[t.status]}</span></p>
                <p className="text-muted">{t.reason} · recorded {fmtDate(t.created_at.slice(0, 10))}</p>
              </div>
              {(t.status === "proposed" || t.status === "disputed") && (
                <div className="flex gap-2">
                  <Button variant="ghost" className="min-h-8 px-2" onClick={() => resolve(t, "approve")}>Apply</Button>
                  <Button variant="ghost" className="min-h-8 px-2 text-danger hover:bg-danger-soft" onClick={() => resolve(t, "reject")}>Reject</Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {form && <DepositForm form={form} tenancyId={tenancyId} onClose={() => setForm(null)} onDone={() => { setForm(null); load(); onChanged?.(); }} />}
    </section>
  );
}

function DepositForm({ form, tenancyId, onClose, onDone }) {
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState(form.kind === "refund" ? "Deposit refunded" : "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError("");
    try {
      await post(`/api/tenancies/${tenancyId}/deposit/${form.path}`, { amount, reason });
      onDone();
    } catch (err) { setError(err.fields?.amount?.[0] || err.fields?.reason?.[0] || err.message); }
    finally { setBusy(false); }
  };
  return (
    <Modal title={form.title} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <TextField label="Amount (₹)" type="number" min="0.01" step="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} />
        <TextField label="Reason" required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)}
          placeholder={form.kind === "deduction" ? "Broken door, missing key..." : ""} />
        {form.kind === "deduction" && <p className="text-sm text-muted">The tenant is told and can dispute it before you apply it.</p>}
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy}>Save</Button></div>
      </form>
    </Modal>
  );
}
