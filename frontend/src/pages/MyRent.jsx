import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { get } from "../api";
import { ChargeStatus } from "../components/ChargeStatus";
import { EmptyState, Notice, Spinner } from "../components/ui";
import { METHOD_LABELS, fmtDate, inr } from "../format";

/** Tenant's own rent: what is due, what they paid, and receipts. Read-only. */
export function TenantRent({ tenancy }) {
  const [led, setLed] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { get(`/api/portal/tenancies/${tenancy.id}/ledger`).then(setLed).catch((e) => setError(e.message)); }, [tenancy.id]);
  if (error) return <Notice>{error}</Notice>;
  if (!led) return <Spinner />;

  const due = led.charges.filter((c) => !c.is_void && c.outstanding > 0);
  const history = led.charges.filter((c) => !c.is_void && c.outstanding <= 0);
  const balance = led.balance;

  return (
    <div className="mt-5 space-y-5">
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <div className="rounded-md bg-slate-soft/60 p-3"><dt className="text-xs text-muted">Still to pay</dt>
          <dd className="num mt-0.5 text-xl font-bold">{inr(balance.outstanding)}</dd></div>
        <div className="rounded-md bg-slate-soft/60 p-3"><dt className="text-xs text-muted">Paid so far</dt>
          <dd className="num mt-0.5 text-xl font-bold">{inr(balance.paid)}</dd></div>
        {Number(balance.credit) > 0 && <div className="rounded-md bg-pine-soft p-3"><dt className="text-xs text-pine-dark">Advance credit</dt>
          <dd className="num mt-0.5 text-xl font-bold text-pine-dark">{inr(balance.credit)}</dd></div>}
      </dl>

      <section>
        <h3 className="mb-2 font-bold">Due</h3>
        {due.length === 0 ? <EmptyState title="Nothing due" body="You are up to date." /> : (
          <ul className="surface divide-y divide-line overflow-hidden">
            {due.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                <div>
                  <p className="font-semibold">{c.description}</p>
                  <p className="text-sm text-muted">Due {fmtDate(c.due_date)}{Number(c.paid) > 0 ? ` · ${inr(c.paid)} paid` : ""}</p>
                </div>
                <div className="text-right">
                  <p className="num font-bold">{inr(c.outstanding)}</p>
                  <ChargeStatus c={c} />
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h3 className="mb-2 font-bold">Payment history</h3>
        {led.payments.filter((p) => !p.is_void).length === 0 ? <p className="text-sm text-muted">No payments recorded yet.</p> : (
          <ul className="surface divide-y divide-line overflow-hidden">
            {led.payments.filter((p) => !p.is_void).map((p) => (
              <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
                <div>
                  <p className="font-semibold num">{inr(p.amount)} · {fmtDate(p.paid_on)}</p>
                  <p className="text-muted">{METHOD_LABELS[p.method]} · {p.receipt_number}</p>
                </div>
                <Link to={`/my-receipts/${p.id}`} className="font-semibold text-pine hover:underline">Receipt</Link>
              </li>
            ))}
          </ul>
        )}
      </section>
      {history.length > 0 && <p className="text-xs text-muted">{history.length} past month{history.length === 1 ? "" : "s"} fully paid.</p>}
    </div>
  );
}
