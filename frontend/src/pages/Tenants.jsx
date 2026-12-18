import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { get } from "../api";
import TenantForm from "../components/TenantForm";
import { Button, EmptyState, Notice, PageHeader, Spinner } from "../components/ui";
import { Avatar } from "../art/illustrations";

const TABS = [["", "All"], ["current", "Current"], ["previous", "Not renting"]];

export default function Tenants() {
  const nav = useNavigate();
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [archived, setArchived] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    const qs = new URLSearchParams({ per_page: "100" });
    if (status) qs.set("status", status);
    if (search) qs.set("search", search);
    if (archived) qs.set("archived", "true");
    try { setData(await get(`/api/tenants?${qs}`)); setError(""); } catch (e) { setError(e.message); }
  }, [status, search, archived]);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);

  return (
    <div>
      <PageHeader eyebrow="People" title="Tenants" actions={<Button onClick={() => setAdding(true)}>Add tenant</Button>} />
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded-md border border-line bg-white p-0.5" role="group" aria-label="Filter tenants">
          {TABS.map(([v, l]) => (
            <button key={v} onClick={() => setStatus(v)} aria-pressed={status === v}
              className={`rounded px-3 py-1.5 text-sm font-semibold ${status === v ? "bg-pine text-white" : "text-ink hover:bg-slate-soft"}`}>{l}</button>
          ))}
        </div>
        <input aria-label="Search tenants" placeholder="Search name, phone or email" value={search} onChange={(e) => setSearch(e.target.value)}
          className="min-h-10 w-full rounded-md border border-line bg-white px-3 text-sm sm:w-64" />
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} className="h-4 w-4 accent-pine" /> Show archived
        </label>
      </div>
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && data.items.length === 0 && (
        search || status || archived
          ? <EmptyState art="tenants" title="No tenants match" body="Try a different search or filter." />
          : <EmptyState art="tenants" title="Add your first tenant" body="Save their contact details, then move them into a unit to start an agreement."
              action={<Button onClick={() => setAdding(true)}>Add tenant</Button>} />
      )}
      {data && data.items.length > 0 && (
        <ul className="surface divide-y divide-line overflow-hidden">
          {data.items.map((t) => (
            <li key={t.id}>
              <Link to={`/tenants/${t.id}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 transition hover:bg-pine-soft/40">
                <div className="flex min-w-0 items-center gap-3">
                  <Avatar name={t.full_name} size={42} />
                  <div className="min-w-0">
                  <p className="font-semibold">{t.full_name}</p>
                  <p className="num text-sm text-muted">{t.phone}{t.email ? ` · ${t.email}` : ""}</p>
                  </div>
                </div>
                <div className="text-right text-sm">
                  {t.current_tenancy
                    ? <p><span className="font-semibold">{t.current_tenancy.unit_label}</span> <span className="text-muted">· {t.current_tenancy.property_name}</span></p>
                    : <p className="text-muted">Not renting</p>}
                  <p className="text-xs text-muted">{t.has_account ? "Has an account" : t.invite_pending ? "Invite sent" : ""}</p>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {adding && <TenantForm onClose={() => setAdding(false)} onSaved={(t) => nav(`/tenants/${t.id}`)} />}
    </div>
  );
}
