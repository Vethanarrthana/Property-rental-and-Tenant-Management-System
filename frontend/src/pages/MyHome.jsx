import { useEffect, useState } from "react";
import { get } from "../api";
import { EmptyState, Notice, Spinner } from "../components/ui";
import { fmtDate, inr } from "../format";
import { ExpiryBadge } from "./TenancyDetail";
import { TenantRent } from "./MyRent";
import TenantDeposit from "../components/TenantDeposit";

export default function MyHome() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { get("/api/portal/tenancies").then((d) => setItems(d.items)).catch((e) => setError(e.message)); }, []);

  if (error) return <Notice>{error}</Notice>;
  if (!items) return <Spinner />;
  return (
    <div>
      <h1 className="mb-6 text-3xl font-bold">My home</h1>
      {items.length === 0 && <EmptyState art="properties" title="No tenancy linked yet" body="When your owner moves you into a unit, it will appear here." />}
      <div className="space-y-4">
        {items.map((t) => (
          <section key={t.id} className="surface p-6">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="text-xl font-bold">{t.unit.label} <span className="font-medium text-muted">· {t.unit.property_name}</span></h2>
                <p className="text-sm text-muted">{t.unit.address}</p>
              </div>
              <span className={`rounded px-2 py-0.5 text-xs font-semibold ${t.status === "active" ? "bg-pine-soft text-pine-dark" : "bg-slate-soft"}`}>
                {t.status === "active" ? "Current" : "Ended"}
              </span>
            </div>
            <dl className="mt-4 grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
              <div><dt className="text-xs text-muted">Moved in</dt><dd className="num mt-0.5 font-semibold">{fmtDate(t.move_in_date)}</dd></div>
              {t.agreement && <>
                <div><dt className="text-xs text-muted">Monthly rent</dt><dd className="num mt-0.5 font-semibold">{inr(t.agreement.monthly_rent)}</dd></div>
                <div><dt className="text-xs text-muted">Rent due on</dt><dd className="mt-0.5 font-semibold">Day {t.agreement.rent_due_day}</dd></div>
                <div><dt className="text-xs text-muted">Security deposit</dt><dd className="num mt-0.5 font-semibold">{inr(t.agreement.security_deposit)}</dd></div>
              </>}
            </dl>
            {t.agreement && (
              <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line pt-4 text-sm">
                <span className="num">Agreement: {fmtDate(t.agreement.start_date)} to {fmtDate(t.agreement.end_date)}</span>
                <ExpiryBadge a={t.agreement} />
              </div>
            )}
            <TenantRent tenancy={t} />
            <TenantDeposit tenancyId={t.id} />
            <p className="mt-4 text-sm text-muted">
              Owner: {t.owner.name}{t.owner.phone && <> · <a className="font-semibold text-pine" href={`tel:${t.owner.phone}`}>{t.owner.phone}</a></>}
            </p>
          </section>
        ))}
      </div>
    </div>
  );
}
