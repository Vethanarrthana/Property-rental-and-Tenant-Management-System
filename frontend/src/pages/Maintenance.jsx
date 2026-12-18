import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { get, post } from "../api";
import NewRequestModal from "../components/NewRequestModal";
import { PriorityTag, RequestStatus } from "../components/RequestStatus";
import VendorForm from "../components/VendorForm";
import { Button, EmptyState, Notice, Spinner } from "../components/ui";
import { CATEGORY_LABELS, fmtDate, inr } from "../format";

const TABS = [["requests", "Repairs"], ["vendors", "Vendors"]];
const FILTERS = [["open", "Still open"], ["resolved", "Resolved"], ["closed", "Closed"], ["", "All"]];

function Requests() {
  const [filter, setFilter] = useState("open");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const load = useCallback(() => {
    setData(null);
    get(`/api/maintenance?per_page=100${filter ? `&status=${filter}` : ""}`).then(setData).catch((e) => setError(e.message));
  }, [filter]);
  useEffect(() => { load(); }, [load]);

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-md border border-line bg-white p-0.5" role="group" aria-label="Filter repairs">
          {FILTERS.map(([v, l]) => (
            <button key={l} onClick={() => setFilter(v)} aria-pressed={filter === v}
              className={`rounded px-3 py-1.5 text-sm font-semibold ${filter === v ? "bg-pine text-white" : "text-ink hover:bg-slate-soft"}`}>{l}</button>
          ))}
        </div>
        <Button onClick={() => setAdding(true)}>Log a repair</Button>
      </div>
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && data.items.length === 0 && (
        <EmptyState art="repairs" title="No repairs here" body="Repairs logged by you or reported by tenants appear here." />
      )}
      {data && data.items.length > 0 && (
        <ul className="surface divide-y divide-line overflow-hidden">
          {data.items.map((r) => (
            <li key={r.id}>
              <Link to={`/maintenance/${r.id}`} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-slate-soft/60">
                <div className="min-w-0">
                  <p className="font-semibold">{r.title}</p>
                  <p className="text-sm text-muted">{r.unit_label} · {r.property_name}{r.tenant_name ? ` · ${r.tenant_name}` : ""}</p>
                  <p className="text-xs text-muted">{CATEGORY_LABELS[r.category]} · logged {fmtDate(r.created_at.slice(0, 10))}</p>
                </div>
                <div className="flex flex-col items-end gap-1 text-right">
                  <RequestStatus status={r.status} />
                  <PriorityTag priority={r.priority} />
                  {r.cost && <span className="num text-sm">{inr(r.cost)}</span>}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {adding && <NewRequestModal onClose={() => setAdding(false)} onDone={(r) => { setAdding(false); load(); }} />}
    </>
  );
}

function Vendors() {
  const [data, setData] = useState(null);
  const [archived, setArchived] = useState(false);
  const [editing, setEditing] = useState(null); // {} new, vendor edit
  const [error, setError] = useState("");
  const load = useCallback(() => {
    setData(null);
    get(`/api/vendors?per_page=100${archived ? "&archived=true" : ""}`).then(setData).catch((e) => setError(e.message));
  }, [archived]);
  useEffect(() => { load(); }, [load]);
  const toggle = async (v) => {
    try { await post(`/api/vendors/${v.id}/${v.is_archived ? "restore" : "archive"}`); load(); }
    catch (e) { setError(e.message); }
  };

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} className="h-4 w-4 accent-pine" /> Show archived
        </label>
        <Button onClick={() => setEditing({})}>Add vendor</Button>
      </div>
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && data.items.length === 0 && <EmptyState art="repairs" title="No vendors yet" body="Add the plumbers, electricians and others you call on. You assign them to repairs." />}
      {data && data.items.length > 0 && (
        <ul className="surface divide-y divide-line overflow-hidden">
          {data.items.map((v) => (
            <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
              <div>
                <p className="font-semibold">{v.name} <span className="font-normal text-muted">· {v.trade}</span></p>
                <p className="num text-sm text-muted">{v.phone}</p>
              </div>
              <div className="flex gap-2">
                {!v.is_archived && <Button variant="ghost" className="min-h-8 px-2" onClick={() => setEditing(v)}>Edit</Button>}
                <Button variant="ghost" className="min-h-8 px-2" onClick={() => toggle(v)}>{v.is_archived ? "Restore" : "Archive"}</Button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {editing && <VendorForm vendor={editing.id ? editing : null} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load(); }} />}
    </>
  );
}

export default function Maintenance() {
  const [tab, setTab] = useState("requests");
  return (
    <div>
      <h1 className="mb-6 text-3xl font-bold">Maintenance</h1>
      <div className="mb-5 inline-flex rounded-md border border-line bg-white p-0.5" role="group" aria-label="Section">
        {TABS.map(([v, l]) => (
          <button key={v} onClick={() => setTab(v)} aria-pressed={tab === v}
            className={`rounded px-3 py-1.5 text-sm font-semibold ${tab === v ? "bg-pine text-white" : "text-ink hover:bg-slate-soft"}`}>{l}</button>
        ))}
      </div>
      {tab === "requests" ? <Requests /> : <Vendors />}
    </div>
  );
}
