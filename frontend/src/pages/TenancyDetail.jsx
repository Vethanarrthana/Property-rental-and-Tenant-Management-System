import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { get, patch, post } from "../api";
import { ChargeStatus } from "../components/ChargeStatus";
import RecordPaymentModal from "../components/RecordPaymentModal";
import VoidModal from "../components/VoidModal";
import DepositPanel from "../components/DepositPanel";
import { Button, EmptyState, Modal, Notice, Spinner, TextField } from "../components/ui";
import { AGREEMENT_LABELS, CHARGE_LABELS, METHOD_LABELS, addDaysIso, escalate, fmtDate, inr, oneYearTerm, todayIso } from "../format";

export function ExpiryBadge({ a }) {
  if (a.status !== "active") return <span className="rounded bg-slate-soft px-2 py-0.5 text-xs font-semibold">{AGREEMENT_LABELS[a.status]}</span>;
  const d = a.days_to_expiry;
  const [cls, text] = d < 0 ? ["bg-danger-soft text-danger", `Expired ${-d} days ago`]
    : d <= 60 ? ["bg-amber-soft text-amber", d === 0 ? "Ends today" : `Ends in ${d} days`]
    : ["bg-pine-soft text-pine-dark", `${d} days left`];
  return <span className={`rounded px-2 py-0.5 text-xs font-semibold ${cls}`}>{text}</span>;
}

function useForm(initial) {
  const [f, setF] = useState(initial);
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const run = async (fn) => {
    setBusy(true); setError(""); setErrors({});
    try { await fn(); }
    catch (err) { setErrors(err.fields || {}); setError(Object.keys(err.fields || {}).length ? "Please correct the highlighted fields." : err.message); }
    finally { setBusy(false); }
  };
  return { f, setF, set, errors, error, busy, run };
}

function EndModal({ tenancy, onClose, onDone }) {
  const { f, set, errors, error, busy, run } = useForm({ move_out_date: todayIso() });
  return (
    <Modal title="End this tenancy" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); run(async () => { await post(`/api/tenancies/${tenancy.id}/end`, f); onDone(); }); }} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <p className="text-sm">The unit becomes available again and the agreement is closed. Rent and deposit records are kept.</p>
        <TextField label="Move-out date" type="date" required min={tenancy.move_in_date} max={todayIso()} value={f.move_out_date}
          onChange={set("move_out_date")} error={errors.move_out_date} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="danger" busy={busy}>End tenancy</Button>
        </div>
      </form>
    </Modal>
  );
}

function RenewModal({ agreement: a, onClose, onDone }) {
  const start = addDaysIso(a.end_date, 1);
  const { f, set, errors, error, busy, run } = useForm({
    start_date: start, end_date: oneYearTerm(start), monthly_rent: escalate(a.monthly_rent, a.escalation_percent),
    security_deposit: a.security_deposit,
  });
  return (
    <Modal title="Renew agreement" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); run(async () => { await post(`/api/agreements/${a.id}/renew`, f); onDone(); }); }} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <p className="text-sm text-muted">The current agreement is kept as history. Rent is pre-filled with the agreed {Number(a.escalation_percent)}% increase.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="New term starts" type="date" required value={f.start_date} onChange={set("start_date")} error={errors.start_date} />
          <TextField label="New term ends" type="date" required value={f.end_date} onChange={set("end_date")} error={errors.end_date} />
          <TextField label="Monthly rent (₹)" type="number" min="0" step="0.01" required value={f.monthly_rent} onChange={set("monthly_rent")} error={errors.monthly_rent} />
          <TextField label="Security deposit (₹)" type="number" min="0" step="0.01" value={f.security_deposit} onChange={set("security_deposit")} error={errors.security_deposit}
            hint="Changing the deposit here does not move money. Record top-ups or refunds in the deposit ledger." />
        </div>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy}>Renew</Button>
        </div>
      </form>
    </Modal>
  );
}

function TermsModal({ agreement: a, onClose, onDone }) {
  const { f, set, errors, error, busy, run } = useForm({
    rent_due_day: a.rent_due_day, notice_period_days: a.notice_period_days, late_fee_per_day: a.late_fee_per_day,
    grace_days: a.grace_days, escalation_percent: a.escalation_percent, notes: a.notes ?? "",
  });
  return (
    <Modal title="Edit agreement terms" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); run(async () => {
        await patch(`/api/agreements/${a.id}`, { ...f, rent_due_day: Number(f.rent_due_day), notice_period_days: Number(f.notice_period_days),
          grace_days: Number(f.grace_days), notes: f.notes || null }); onDone(); }); }} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <p className="text-sm text-muted">Rent and dates are fixed for a term. To change them, renew the agreement.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Rent due on day" type="number" min="1" max="28" value={f.rent_due_day} onChange={set("rent_due_day")} error={errors.rent_due_day} />
          <TextField label="Notice period (days)" type="number" min="0" value={f.notice_period_days} onChange={set("notice_period_days")} error={errors.notice_period_days} />
          <TextField label="Grace days" type="number" min="0" max="30" value={f.grace_days} onChange={set("grace_days")} error={errors.grace_days} />
          <TextField label="Late fee per day (₹)" type="number" min="0" step="0.01" value={f.late_fee_per_day} onChange={set("late_fee_per_day")} error={errors.late_fee_per_day} />
          <TextField label="Yearly rent increase (%)" type="number" min="0" max="100" step="0.01" value={f.escalation_percent} onChange={set("escalation_percent")} error={errors.escalation_percent} />
        </div>
        <TextField label="Notes" value={f.notes} onChange={set("notes")} error={errors.notes} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy}>Save</Button>
        </div>
      </form>
    </Modal>
  );
}

function RentStartModal({ tenancy, onClose, onDone }) {
  const { f, set, errors, error, busy, run } = useForm({ rent_start_date: tenancy.rent_start_date });
  return (
    <Modal title="Rent start date" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); run(async () => { await patch(`/api/tenancies/${tenancy.id}/rent-start`, f); onDone(); }); }} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <p className="text-sm text-muted">Rent is tracked from this date. Use it to start tracking an existing tenant without back-billing earlier months. Charges are recalculated automatically. Payments already recorded are kept.</p>
        <TextField label="Track rent from" type="date" required min={tenancy.move_in_date} value={f.rent_start_date} onChange={set("rent_start_date")} error={errors.rent_start_date} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy}>Save</Button>
        </div>
      </form>
    </Modal>
  );
}

const Fact = ({ label, children }) => (
  <div><dt className="text-xs text-muted">{label}</dt><dd className="num mt-0.5 text-sm font-semibold">{children}</dd></div>
);

export default function TenancyDetail() {
  const { id } = useParams();
  const [t, setT] = useState(null);
  const [error, setError] = useState("");
  const [notFound, setNotFound] = useState(false);
  const [modal, setModal] = useState(null); // "end" | "renew" | "terms" | "pay" | "rent-start" | {void}
  const [led, setLed] = useState(null);
  const [showVoid, setShowVoid] = useState(false);

  const load = useCallback(async () => {
    try {
      setT((await get(`/api/tenancies/${id}`)).tenancy);
      setLed(await get(`/api/tenancies/${id}/ledger`));
    } catch (e) { e.status === 404 ? setNotFound(true) : setError(e.message); }
  }, [id]);
  useEffect(() => { load(); }, [load]);
  const done = () => { setModal(null); load(); };
  const dueCount = led ? led.charges.filter((c) => !c.is_void && c.outstanding > 0).length : 0;

  if (notFound) return <EmptyState art="documents" title="Tenancy not found" action={<Link to="/tenants" className="font-semibold text-pine">Back to tenants</Link>} />;
  if (error) return <Notice>{error}</Notice>;
  if (!t) return <Spinner />;

  const current = t.agreements.find((a) => a.status === "active");
  const past = t.agreements.filter((a) => a !== current);
  const active = t.status === "active";

  return (
    <div>
      <Link to={`/tenants/${t.tenant.id}`} className="text-sm font-semibold text-pine hover:underline">{t.tenant.full_name}</Link>
      <div className="mt-2 mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold">{t.unit.label} <span className="text-xl font-medium text-muted">· {t.unit.property_name}</span></h1>
          <p className="text-sm text-muted">
            {t.tenant.full_name} · moved in {fmtDate(t.move_in_date)}{t.move_out_date ? `, moved out ${fmtDate(t.move_out_date)}` : ""}
          </p>
        </div>
        {active && <Button variant="danger" onClick={() => setModal("end")}>End tenancy</Button>}
      </div>
      {!active && <div className="mb-4"><Notice tone="info">This tenancy has ended. The record is kept for your history.</Notice></div>}

      <section className="mb-6 rounded-lg border border-line bg-white p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xl font-bold">{current ? "Current agreement" : "Last agreement"}</h2>
          {(current || t.agreements[0]) && <ExpiryBadge a={current || t.agreements[0]} />}
        </div>
        {(() => {
          const a = current || t.agreements[0];
          if (!a) return <p className="text-sm text-muted">No agreement on record.</p>;
          return (
            <>
              <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                <Fact label="Monthly rent">{inr(a.monthly_rent)}</Fact>
                <Fact label="Security deposit">{inr(a.security_deposit)}</Fact>
                <Fact label="Term">{fmtDate(a.start_date)} to {fmtDate(a.end_date)}</Fact>
                <Fact label="Rent due on">Day {a.rent_due_day}</Fact>
                <Fact label="Notice period">{a.notice_period_days} days</Fact>
                <Fact label="Late fee">{Number(a.late_fee_per_day) ? `${inr(a.late_fee_per_day)}/day after ${a.grace_days} days` : "None"}</Fact>
                <Fact label="Yearly increase">{Number(a.escalation_percent)}%</Fact>
                <Fact label="Deposit received">{inr(t.deposit_received)}</Fact>
              </dl>
              {a.notes && <p className="mt-4 text-sm">{a.notes}</p>}
              {active && a.status === "active" && (
                <div className="mt-5 flex flex-wrap gap-2">
                  <Button onClick={() => setModal("renew")}>Renew</Button>
                  <Button variant="secondary" onClick={() => setModal("terms")}>Edit terms</Button>
                </div>
              )}
            </>
          );
        })()}
      </section>

      <section className="mb-6">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xl font-bold">Rent account</h2>
          <div className="flex gap-2">
            {active && <Button variant="secondary" onClick={() => setModal("rent-start")}>Rent start date</Button>}
            <Button onClick={() => setModal("pay")}>Record payment</Button>
          </div>
        </div>
        {led && (
          <>
            <dl className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[["Charged", led.balance.charged], ["Paid", led.balance.paid], ["Outstanding", led.balance.outstanding],
                ["Advance credit", led.balance.credit]].map(([l, v]) => (
                <div key={l} className="rounded-lg border border-line bg-white p-3"><dt className="text-xs text-muted">{l}</dt>
                  <dd className="num mt-0.5 font-bold">{inr(v)}</dd></div>
              ))}
            </dl>
            {dueCount === 0 && led.charges.length === 0 && <EmptyState art="documents" title="No rent charged yet" body="Charges appear once rent starts, or change the rent start date." />}
            {(led.charges.some((c) => c.is_void) || led.payments.some((p) => p.is_void)) && (
              <label className="mb-3 flex items-center gap-2 text-sm text-muted">
                <input type="checkbox" checked={showVoid} onChange={(e) => setShowVoid(e.target.checked)} className="h-4 w-4 accent-pine" />
                Show voided items ({led.charges.filter((c) => c.is_void).length + led.payments.filter((p) => p.is_void).length})
              </label>
            )}
            {led.charges.length > 0 && (
              <div className="surface overflow-x-auto">
                <table className="table-modern w-full min-w-[600px] text-left text-sm">
                  <thead className="border-b border-line bg-slate-soft/60 text-muted">
                    <tr><th className="px-4 py-2 font-semibold">Charge</th><th className="px-4 py-2 font-semibold">Due</th>
                      <th className="px-4 py-2 text-right font-semibold">Amount</th><th className="px-4 py-2 text-right font-semibold">Outstanding</th>
                      <th className="px-4 py-2 font-semibold">Status</th><th className="sticky-actions px-4 py-2"><span className="sr-only">Actions</span></th></tr>
                  </thead>
                  <tbody>
                    {led.charges.filter((c) => showVoid || !c.is_void).map((c) => (
                      <tr key={c.id} className={`border-b border-line last:border-0 ${c.is_void ? "text-muted line-through" : ""}`}>
                        <td className="px-4 py-3">{c.description}<p className="text-xs text-muted no-underline">{CHARGE_LABELS[c.charge_type]}{c.is_void && c.void_reason ? ` · ${c.void_reason}` : ""}</p></td>
                        <td className="num px-4 py-3">{fmtDate(c.due_date)}</td>
                        <td className="num px-4 py-3 text-right">{inr(c.amount)}</td>
                        <td className="num px-4 py-3 text-right font-semibold">{c.is_void ? "—" : inr(c.outstanding)}</td>
                        <td className="px-4 py-3"><ChargeStatus c={c} /></td>
                        <td className="sticky-actions px-4 py-3 text-right whitespace-nowrap">
                          {!c.is_void && c.outstanding > 0 && <Button variant="ghost" className="min-h-8 px-2" onClick={() => setModal({ pay: c })}>Record</Button>}
                          {!c.is_void && Number(c.accrued_late_fee) > 0 && c.charge_type === "rent" && (
                            <Button variant="ghost" className="min-h-8 px-2" onClick={async () => { await post(`/api/charges/${c.id}/late-fee`); load(); }}>Late fee {inr(c.accrued_late_fee)}</Button>
                          )}
                          {!c.is_void && Number(c.paid) === 0 && (
                            <Button variant="ghost" className="min-h-8 px-2 text-danger hover:bg-danger-soft"
                              onClick={() => setModal({ void: { url: `/api/charges/${c.id}/void`, title: "Void this charge?",
                                body: `${c.description} for ${inr(c.amount)} will be removed from what is owed.` } })}>Void</Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {led.payments.length > 0 && (
              <div className="mt-4 overflow-x-auto rounded-lg border border-line bg-white">
                <table className="table-modern w-full min-w-[600px] text-left text-sm">
                  <thead className="border-b border-line bg-slate-soft/60 text-muted">
                    <tr><th className="px-4 py-2 font-semibold">Receipt</th><th className="px-4 py-2 font-semibold">Date</th>
                      <th className="px-4 py-2 font-semibold">Method</th><th className="px-4 py-2 text-right font-semibold">Amount</th>
                      <th className="px-4 py-2 font-semibold">Status</th><th className="px-4 py-2"><span className="sr-only">Actions</span></th></tr>
                  </thead>
                  <tbody>
                    {led.payments.filter((p) => showVoid || !p.is_void).map((p) => (
                      <tr key={p.id} className={`border-b border-line last:border-0 ${p.is_void ? "text-muted line-through" : ""}`}>
                        <td className="num px-4 py-3"><Link className="font-semibold text-pine hover:underline" to={`/payments/${p.id}/receipt`}>{p.receipt_number}</Link></td>
                        <td className="num px-4 py-3">{fmtDate(p.paid_on)}</td>
                        <td className="px-4 py-3">{METHOD_LABELS[p.method]}{p.reference && <p className="text-xs text-muted">{p.reference}</p>}</td>
                        <td className="num px-4 py-3 text-right font-semibold">{inr(p.amount)}</td>
                        <td className="px-4 py-3">{p.is_void ? <span className="text-xs no-underline text-danger">Void: {p.void_reason}</span> : <span className="text-xs text-pine-dark no-underline">Recorded</span>}</td>
                        <td className="px-4 py-3 text-right whitespace-nowrap">
                          {!p.is_void && <Button variant="ghost" className="min-h-8 px-2 text-danger hover:bg-danger-soft"
                            onClick={() => setModal({ void: { url: `/api/payments/${p.id}/void`, title: "Void this payment?",
                              body: `Receipt ${p.receipt_number} for ${inr(p.amount)} will be removed from the totals. The record is kept.` } })}>Void</Button>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>

      <div className="mb-6"><DepositPanel tenancyId={t.id} ended={!active} onChanged={load} /></div>

      {past.length > 0 && (
        <section>
          <h2 className="mb-3 text-xl font-bold">Earlier agreements</h2>
          <ul className="surface divide-y divide-line overflow-hidden">
            {past.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
                <span className="num">{fmtDate(a.start_date)} to {fmtDate(a.end_date)} · {inr(a.monthly_rent)}/month</span>
                <ExpiryBadge a={a} />
              </li>
            ))}
          </ul>
        </section>
      )}

      {modal === "end" && <EndModal tenancy={t} onClose={() => setModal(null)} onDone={done} />}
      {modal === "renew" && current && <RenewModal agreement={current} onClose={() => setModal(null)} onDone={done} />}
      {modal === "terms" && current && <TermsModal agreement={current} onClose={() => setModal(null)} onDone={done} />}
      {modal === "pay" && <RecordPaymentModal tenancyId={t.id} onClose={() => setModal(null)} onDone={done} />}
      {modal?.pay && <RecordPaymentModal tenancyId={t.id} defaultChargeId={modal.pay.id} defaultAmount={modal.pay.outstanding}
        onClose={() => setModal(null)} onDone={done} />}
      {modal?.void && <VoidModal {...modal.void} onClose={() => setModal(null)} onDone={done} />}
      {modal === "rent-start" && <RentStartModal tenancy={t} onClose={() => setModal(null)} onDone={done} />}
    </div>
  );
}
