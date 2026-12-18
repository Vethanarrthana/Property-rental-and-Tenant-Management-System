import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { get, post } from "../api";
import { ChargeStatus } from "../components/ChargeStatus";
import RecordPaymentModal from "../components/RecordPaymentModal";
import VoidModal from "../components/VoidModal";
import { Button, EmptyState, Notice, Spinner } from "../components/ui";
import { CHARGE_LABELS, fmtDate, fmtMonth, inr, monthIso } from "../format";

const TABS = [["month", "This month"], ["overdue", "Overdue"]];

export default function Rent() {
  const [tab, setTab] = useState("month");
  const [month, setMonth] = useState(monthIso());
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [paying, setPaying] = useState(null);
  const [voiding, setVoiding] = useState(null);
  const [tenancies, setTenancies] = useState(null);
  const [actionError, setActionError] = useState("");

  const load = useCallback(async () => {
    const qs = tab === "overdue" ? "overdue=true" : `month=${month}`;
    try { setData(await get(`/api/rent/charges?${qs}`)); setError(""); } catch (e) { setError(e.message); }
  }, [tab, month]);
  useEffect(() => { setData(null); load(); }, [load]);

  const lateFee = async (c) => {
    setActionError("");
    try { await post(`/api/charges/${c.id}/late-fee`); load(); }
    catch (e) { setActionError(e.message); }
  };

  const rowActions = (c) => (
    <>
      {!c.is_void && c.outstanding > 0 && (
        <Button variant="ghost" className="min-h-8 px-2" onClick={() => setPaying({ tenancyId: c.tenancy_id, charge: c })}>Record</Button>
      )}
      {!c.is_void && Number(c.accrued_late_fee) > 0 && c.charge_type === "rent" && (
        <Button variant="ghost" className="min-h-8 px-2" onClick={() => lateFee(c)}>Late fee {inr(c.accrued_late_fee)}</Button>
      )}
      {!c.is_void && Number(c.paid) === 0 && (
        <Button variant="ghost" className="min-h-8 px-2 text-danger hover:bg-danger-soft"
          onClick={() => setVoiding({ url: `/api/charges/${c.id}/void`, title: "Void this charge?",
            body: `${c.description} for ${inr(c.amount)} will be removed from what is owed. The record is kept.` })}>Void</Button>
      )}
    </>
  );

  const s = data?.summary;
  const items = data?.items ?? [];

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-3xl font-bold">Rent</h1>
        <div className="flex flex-wrap items-center gap-2">
          {tab === "month" && <input type="month" aria-label="Month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)}
            className="min-h-10 rounded-md border border-line bg-white px-3 text-sm" />}
          <Link to="/payments" className="text-sm font-semibold text-pine hover:underline">All payments</Link>
          <Button onClick={async () => {
            if (!tenancies) {
              const d = await get("/api/tenancies?status=active&per_page=100");
              setTenancies(d.items.map((t) => ({ id: t.id, tenant_name: t.tenant.full_name, unit_label: t.unit.label,
                property_name: t.unit.property_name })));
            }
            setPaying({});
          }}>Record payment</Button>
        </div>
      </div>

      <div className="mb-5 inline-flex rounded-md border border-line bg-white p-0.5" role="group" aria-label="View">
        {TABS.map(([v, l]) => (
          <button key={v} onClick={() => setTab(v)} aria-pressed={tab === v}
            className={`rounded px-3 py-1.5 text-sm font-semibold ${tab === v ? "bg-pine text-white" : "text-ink hover:bg-slate-soft"}`}>{l}</button>
        ))}
      </div>

      {s && (
        <dl className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            [tab === "overdue" ? "Overdue" : "Expected", inr(tab === "overdue" ? s.overdue : s.charged)],
            ["Paid toward these", inr(s.paid)],
            ["Still to collect", inr(s.outstanding)],
            [tab === "overdue" ? "Overdue items" : "Overdue this month", s.overdue_count],
          ].map(([label, value]) => (
            <div key={label} className="surface p-5">
              <dt className="text-xs text-muted">{label}</dt>
              <dd className="num mt-1 text-xl font-bold">{value}</dd>
            </div>
          ))}
        </dl>
      )}

      {actionError && <div className="mb-4"><Notice>{actionError}</Notice></div>}
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && items.length === 0 && (
        <EmptyState art="rent" title={tab === "overdue" ? "Nothing overdue" : "No rent due this month"}
          body={tab === "overdue" ? "Every charge that has passed its due date is paid." : "Charges appear here once tenants are in a unit and their rent is due."} />
      )}
      {items.length > 0 && (
        <>
          {/* wide screens: a table with five columns that fits without sideways scrolling */}
          <div className="surface hidden overflow-hidden lg:block">
            <table className="table-modern w-full text-left text-sm">
              <thead className="border-b border-line bg-slate-soft/60">
                <tr>
                  <th className="py-2 font-semibold">Tenant</th>
                  <th className="py-2 font-semibold">Charge</th>
                  <th className="py-2 text-right font-semibold">Outstanding</th>
                  <th className="py-2 font-semibold">Status</th>
                  <th className="py-2"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {items.map((c) => (
                  <tr key={c.id} className={`border-b border-line align-top last:border-0 ${c.is_void ? "text-muted" : ""}`}>
                    <td className="py-3">
                      <Link to={`/tenancies/${c.tenancy_id}`} className="font-semibold hover:underline">{c.tenant_name}</Link>
                      <p className="text-xs text-muted">{c.unit_label} · {c.property_name}</p>
                    </td>
                    <td className="py-3">
                      <p className={c.is_void ? "line-through" : ""}>{c.description}</p>
                      <p className="text-xs text-muted">Due {fmtDate(c.due_date)} · {CHARGE_LABELS[c.charge_type]}{tab === "overdue" ? ` · ${fmtMonth(c.period_month)}` : ""}</p>
                    </td>
                    <td className="num whitespace-nowrap py-3 text-right">
                      <p className="font-semibold">{c.is_void ? "—" : inr(c.outstanding)}</p>
                      <p className="text-xs text-muted">of {inr(c.amount)}</p>
                    </td>
                    <td className="py-3">
                      <ChargeStatus c={c} />
                      {c.is_void && c.void_reason && <p className="mt-1 text-xs text-muted">{c.void_reason}</p>}
                    </td>
                    <td className="py-3 text-right"><div className="flex flex-wrap justify-end gap-x-1">{rowActions(c)}</div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* phones and tablets: one card per charge */}
          <ul className="space-y-3 lg:hidden">
            {items.map((c) => (
              <li key={c.id} className="surface p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <Link to={`/tenancies/${c.tenancy_id}`} className="font-semibold hover:underline">{c.tenant_name}</Link>
                    <p className="text-xs text-muted">{c.unit_label} · {c.property_name}</p>
                  </div>
                  <div className="num shrink-0 text-right">
                    <p className="font-bold">{c.is_void ? "—" : inr(c.outstanding)}</p>
                    <p className="text-xs text-muted">of {inr(c.amount)}</p>
                  </div>
                </div>
                <p className={`mt-2 text-sm ${c.is_void ? "line-through text-muted" : ""}`}>{c.description}</p>
                <p className="text-xs text-muted">Due {fmtDate(c.due_date)} · {CHARGE_LABELS[c.charge_type]}</p>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                  <ChargeStatus c={c} />
                  <div className="flex flex-wrap gap-x-1">{rowActions(c)}</div>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}

      {paying && (
        <RecordPaymentModal
          tenancyId={paying.tenancyId ?? null} tenancies={paying.tenancyId ? null : tenancies}
          charges={[]} defaultChargeId={paying.charge?.id ?? ""} defaultAmount={paying.charge?.outstanding ?? ""}
          onClose={() => setPaying(null)} onDone={() => { setPaying(null); load(); }} />
      )}
      {voiding && <VoidModal {...voiding} onClose={() => setVoiding(null)} onDone={() => { setVoiding(null); load(); }} />}
    </div>
  );
}
