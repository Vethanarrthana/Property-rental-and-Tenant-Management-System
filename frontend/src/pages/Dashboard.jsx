import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { get } from "../api";
import { RequestStatus } from "../components/RequestStatus";
import { Button, EmptyState, Notice, Spinner } from "../components/ui";
import { Building2, CalendarClock, CircleDollarSign, Gauge, AlertTriangle, Sparkles } from "lucide-react";
import { useAuth } from "../auth";
import { HouseArt } from "../art/illustrations";
import { fmtDate, fmtMonth, inr, REQUEST_STATUS } from "../format";

function Kpi({ label, value, sub, tone = "", Icon, accent = "bg-pine-soft text-pine" }) {
  return (
    <div className="surface surface-hover p-5">
      <div className="flex items-start justify-between">
        <p className="eyebrow">{label}</p>
        {Icon && <span className={`grid h-9 w-9 place-items-center rounded-xl ${accent}`}><Icon size={18} /></span>}
      </div>
      <p className={`num mt-3 text-2xl font-bold tracking-tight ${tone}`}>{value}</p>
      {sub && <p className="mt-1 text-xs text-muted">{sub}</p>}
    </div>
  );
}

const PLOT = 170; // height of the bar area in pixels

function compact(v) {
  const n = Number(v);
  if (n >= 100000) return `${(n / 100000).toFixed(n % 100000 ? 1 : 0)}L`;
  if (n >= 1000) return `${(n / 1000).toFixed(n % 1000 ? 1 : 0)}k`;
  return String(n);
}

function MonthlyChart({ series }) {
  const max = Math.max(0, ...series.flatMap((s) => [Number(s.charged), Number(s.collected)]));
  if (max <= 0) {
    return <p className="py-10 text-center text-sm text-muted">No rent has been charged in the last six months. Bars appear here once a tenant moves in.</p>;
  }
  // bars use pixel heights: a percentage height collapses to zero when the parent has no fixed height
  const px = (v) => (Number(v) > 0 ? Math.max(5, Math.round((Number(v) / max) * PLOT)) : 0);
  return (
    <div>
      <div className="flex items-end gap-2 sm:gap-4" role="img"
        aria-label={series.map((s) => `${s.label}: charged ${inr(s.charged)}, received ${inr(s.collected)}`).join(". ")}>
        {series.map((s) => (
          <div key={s.month} className="flex min-w-0 flex-1 flex-col items-center">
            <div className="flex w-full items-end justify-center gap-1.5" style={{ height: PLOT + 18 }}>
              <div className="flex flex-col items-center justify-end">
                <span className="num mb-1 text-[10px] leading-none text-muted">{Number(s.charged) > 0 ? compact(s.charged) : ""}</span>
                <div title={`Charged ${inr(s.charged)}`} className="w-3 rounded-t-md bg-[#b9ccc2] sm:w-6" style={{ height: px(s.charged) }} />
              </div>
              <div className="flex flex-col items-center justify-end">
                <span className="num mb-1 text-[10px] font-semibold leading-none text-pine">{Number(s.collected) > 0 ? compact(s.collected) : ""}</span>
                <div title={`Received ${inr(s.collected)}`} className="w-3 rounded-t-md bg-pine sm:w-6" style={{ height: px(s.collected) }} />
              </div>
            </div>
            <div className="mt-1 h-px w-full bg-line" />
            <span className="mt-2 text-xs text-muted">{s.label}</span>
          </div>
        ))}
      </div>
      <div className="mt-4 flex gap-5 text-xs text-muted">
        <span><span className="mr-1.5 inline-block h-2.5 w-2.5 rounded-sm bg-[#b9ccc2] align-middle" />Charged</span>
        <span><span className="mr-1.5 inline-block h-2.5 w-2.5 rounded-sm bg-pine align-middle" />Received</span>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { get("/api/dashboard").then(setD).catch((e) => setError(e.message)); }, []);

  if (error) return <Notice>{error}</Notice>;
  if (!d) return <Spinner />;

  const none = d.units.total === 0;
  if (none) {
    return (
      <div>
        <h1 className="mb-6 text-3xl font-bold">Dashboard</h1>
        <EmptyState art="properties" title="Welcome" body="Add your first property to see occupancy, rent and repairs here."
          action={<Link to="/properties"><Button>Add property</Button></Link>} />
      </div>
    );
  }

  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  return (
    <div className="space-y-7">
      <section className="hero-gradient relative overflow-hidden rounded-3xl p-7 text-white shadow-xl sm:p-9">
        <div className="grain pointer-events-none absolute inset-0 opacity-60" />
        <div className="relative grid items-center gap-6 md:grid-cols-[1fr_auto]">
          <div>
            <p className="eyebrow !text-white/70">{fmtMonth(`${d.month}-01`)} · as of {fmtDate(d.as_of)}</p>
            <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">{greeting}, {user.full_name.split(" ")[0]}</h1>
            <p className="mt-2 max-w-lg text-white/85">
              {d.occupancy_percent}% of your {d.units.total} units are occupied.
              {d.this_month.outstanding !== "0.00" ? ` ${inr(d.this_month.outstanding)} is still to collect this month.` : " Everything due this month is collected."}
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <Link to="/rent" className="rounded-xl bg-white px-4 py-2 text-sm font-semibold text-pine shadow hover:bg-amber-soft">Record payment</Link>
              <Link to="/maintenance" className="rounded-xl border border-white/30 px-4 py-2 text-sm font-semibold text-white hover:bg-white/10">Repairs</Link>
            </div>
          </div>
          <HouseArt className="hidden h-40 w-auto drop-shadow-2xl md:block" />
        </div>
      </section>

      <section className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi Icon={Gauge} label="Occupancy" value={`${d.occupancy_percent}%`} sub={`${d.units.occupied} of ${d.units.total} units`} />
        <Kpi Icon={CircleDollarSign} label="Expected this month" value={inr(d.this_month.expected)} sub={`${inr(d.this_month.outstanding)} still to collect`} />
        <Kpi Icon={Sparkles} accent="bg-amber-soft text-amber" label="Received this month" value={inr(d.this_month.collected)} sub={`Money in this month. Expenses ${inr(d.this_month.expenses)}`} tone="text-pine" />
        <Kpi Icon={AlertTriangle} accent={d.overdue.count ? "bg-danger-soft text-danger" : "bg-pine-soft text-pine"} label="Overdue" value={inr(d.overdue.amount)}
          sub={`${d.overdue.count} charge${d.overdue.count === 1 ? "" : "s"}`} tone={d.overdue.count ? "text-danger" : ""} />
      </section>

      <section className="surface p-6">
        <div className="mb-5 flex items-center justify-between">
          <h2 className="text-lg font-bold">Rent over six months</h2>
          <span className="flex items-center gap-1 text-xs text-muted"><Building2 size={14} />{d.units.total} units</span>
        </div>
        <MonthlyChart series={d.series} />
      </section>

      <div className="grid gap-6 lg:grid-cols-2 [&>*]:min-w-0">
        <section className="surface p-6">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-lg font-bold">Overdue rent</h2>
            <Link to="/reports" className="text-sm font-semibold text-pine hover:underline">All arrears</Link>
          </div>
          {d.overdue.items.length === 0 ? <p className="text-sm text-muted">Nothing overdue. Well done.</p> : (
            <ul className="divide-y divide-line">
              {d.overdue.items.map((i) => (
                <li key={i.charge_id} className="flex items-center justify-between gap-2 py-2.5 text-sm">
                  <div>
                    <Link to={`/tenancies/${i.tenancy_id}`} className="font-semibold hover:underline">{i.tenant_name}</Link>
                    <p className="text-xs text-muted">{i.unit_label} · {i.property_name} · {i.days_overdue} days overdue</p>
                  </div>
                  <span className="num font-semibold text-danger">{inr(i.owed)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="surface p-6">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-lg font-bold">Agreements ending soon</h2>
            <Link to="/agreements" className="text-sm font-semibold text-pine hover:underline">All agreements</Link>
          </div>
          {d.expiring_agreements.length === 0 ? <p className="text-sm text-muted">No agreements end in the next 60 days.</p> : (
            <ul className="divide-y divide-line">
              {d.expiring_agreements.map((a) => (
                <li key={a.agreement_id} className="flex items-center justify-between gap-2 py-2.5 text-sm">
                  <div>
                    <Link to={`/tenancies/${a.tenancy_id}`} className="font-semibold hover:underline">{a.tenant_name}</Link>
                    <p className="text-xs text-muted">{a.unit_label} · {a.property_name}</p>
                  </div>
                  <span className="text-right text-xs font-semibold text-amber">{a.days_left} days<br /><span className="font-normal text-muted">{fmtDate(a.end_date)}</span></span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="surface p-6">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-lg font-bold">Open repairs <span className="text-muted">({d.open_repairs.count})</span></h2>
            <Link to="/maintenance" className="text-sm font-semibold text-pine hover:underline">All repairs</Link>
          </div>
          {d.open_repairs.items.length === 0 ? <p className="text-sm text-muted">No open repairs.</p> : (
            <ul className="divide-y divide-line">
              {d.open_repairs.items.map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-2 py-2.5 text-sm">
                  <Link to={`/maintenance/${r.id}`} className="font-semibold hover:underline">{r.title}</Link>
                  <RequestStatus status={r.status} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="surface p-6">
          <h2 className="mb-3 text-lg font-bold">Properties this month</h2>
          <div className="overflow-x-auto">
            <table className="table-modern w-full min-w-[300px] text-left text-sm">
              <thead className="text-muted">
                <tr><th className="pb-2 font-semibold">Property</th><th className="pb-2 text-right font-semibold">Occupied</th>
                  <th className="pb-2 text-right font-semibold">Received</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {d.per_property.map((p) => (
                  <tr key={p.property_id}>
                    <td className="py-2 font-semibold"><Link to={`/properties/${p.property_id}`} className="hover:underline">{p.name}</Link></td>
                    <td className="num py-2 text-right">{p.occupied}/{p.units} <span className="text-muted">({p.occupancy}%)</span></td>
                    <td className="num py-2 text-right">{inr(p.collected)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
