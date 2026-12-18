import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { get, patch, post } from "../api";
import { PriorityTag, RequestStatus } from "../components/RequestStatus";
import { Button, EmptyState, Notice, SelectField, Spinner, TextField } from "../components/ui";
import { CATEGORY_LABELS, PRIORITY_LABELS, fmtDate, inr } from "../format";

const NEXT = {
  open: [],
  reopened: [],
  assigned: [["in_progress", "Start work"], ["resolved", "Mark resolved"]],
  in_progress: [["resolved", "Mark resolved"]],
  resolved: [["close", "Close request"], ["reopened", "Reopen"]],
  closed: [["reopened", "Reopen"]],
};

export default function RequestDetail() {
  const { id } = useParams();
  const [r, setR] = useState(null);
  const [vendors, setVendors] = useState([]);
  const [error, setError] = useState("");
  const [notFound, setNotFound] = useState(false);
  const [busy, setBusy] = useState(false);
  const [vendorId, setVendorId] = useState("");
  const [cost, setCost] = useState("");
  const [note, setNote] = useState("");

  const load = useCallback(async () => {
    try {
      const d = (await get(`/api/maintenance/${id}`)).request;
      setR(d);
      setCost(d.cost ?? "");
      setVendorId(d.vendor_id ?? "");
    } catch (e) { e.status === 404 ? setNotFound(true) : setError(e.message); }
  }, [id]);
  useEffect(() => {
    load();
    get("/api/vendors?per_page=100").then((d) => setVendors(d.items)).catch(() => {});
  }, [load]);

  const act = async (fn) => {
    setBusy(true); setError("");
    try { await fn(); await load(); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };
  const move = (to) => act(async () => {
    if (to === "close") return post(`/api/maintenance/${id}/close`);
    await post(`/api/maintenance/${id}/status`, { status: to, note: note.trim() || null });
    setNote("");
  });

  if (notFound) return <EmptyState title="Repair not found" action={<Link to="/maintenance" className="font-semibold text-pine">Back to maintenance</Link>} />;
  if (!r) return error ? <Notice>{error}</Notice> : <Spinner />;

  const actions = NEXT[r.status] ?? [];
  const closed = r.status === "closed";

  return (
    <div>
      <Link to="/maintenance" className="text-sm font-semibold text-pine hover:underline">All repairs</Link>
      <div className="mt-2 mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold">{r.title}</h1>
          <p className="text-sm text-muted">{r.unit_label} · {r.property_name}{r.tenant_name ? ` · ${r.tenant_name}` : ""}</p>
        </div>
        <div className="flex flex-col items-end gap-1"><RequestStatus status={r.status} /><PriorityTag priority={r.priority} /></div>
      </div>
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      <section className="mb-6 rounded-lg border border-line bg-white p-5">
        <dl className="grid gap-4 sm:grid-cols-3">
          <div><dt className="text-xs text-muted">Category</dt><dd className="font-semibold">{CATEGORY_LABELS[r.category]}</dd></div>
          <div><dt className="text-xs text-muted">Vendor</dt><dd className="font-semibold">{r.vendor ? `${r.vendor.name} (${r.vendor.trade})` : "Not assigned"}</dd></div>
          <div><dt className="text-xs text-muted">Cost</dt><dd className="num font-semibold">{r.cost ? inr(r.cost) : "Not recorded"}</dd></div>
        </dl>
        <p className="mt-4 whitespace-pre-line text-sm">{r.description}</p>
      </section>

      <section className="mb-6 space-y-5 rounded-lg border border-line bg-white p-5">
        <h2 className="text-lg font-bold">{closed ? "Closed" : "Next steps"}</h2>
        {!closed && ["open", "reopened", "assigned", "in_progress"].includes(r.status) && (
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[220px] flex-1">
              <SelectField label={r.vendor ? "Change vendor" : "Assign a vendor"} value={vendorId} onChange={(e) => setVendorId(e.target.value)}>
                <option value="">Choose a vendor</option>
                {vendors.map((v) => <option key={v.id} value={v.id}>{v.name} · {v.trade}</option>)}
              </SelectField>
            </div>
            <Button busy={busy} disabled={!vendorId} onClick={() => act(() => post(`/api/maintenance/${id}/assign`, { vendor_id: Number(vendorId) }))}>
              {r.vendor ? "Change" : "Assign"}
            </Button>
            {vendors.length === 0 && <p className="w-full text-sm text-muted">Add a vendor on the Maintenance page first.</p>}
          </div>
        )}
        {actions.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            {actions.map(([to, label]) => {
              const needsNote = to === "reopened";
              const blocked = (to === "in_progress" && !r.vendor_id) || (needsNote && !note.trim());
              return (
                <Button key={to} variant={to === "close" ? "secondary" : "primary"} busy={busy} disabled={blocked}
                  onClick={() => move(to)}>{label}</Button>
              );
            })}
            {actions.some(([to]) => to === "reopened") && <span className="text-xs text-muted">Reopening needs a note on what is still wrong.</span>}
          </div>
        )}
        {!closed && (
          <>
            <div className="flex flex-wrap items-end gap-3 border-t border-line pt-5">
              <div className="w-40">
                <TextField label="Cost (₹)" type="number" min="0.01" step="0.01" value={cost} onChange={(e) => setCost(e.target.value)} />
              </div>
              <Button variant="secondary" busy={busy} disabled={!cost || Number(cost) <= 0}
                onClick={() => act(() => patch(`/api/maintenance/${id}`, { cost }))}>{r.cost ? "Update cost" : "Record cost"}</Button>
              <p className="text-xs text-muted">Recorded costs are added to your expenses.</p>
            </div>
          </>
        )}
        <div className="flex flex-wrap items-end gap-3 border-t border-line pt-5">
          <div className="min-w-[220px] flex-1">
            <TextField label="Note" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Visited the flat, parts ordered..." />
          </div>
          <Button variant="secondary" busy={busy} disabled={!note.trim() || closed}
            onClick={() => act(async () => { await patch(`/api/maintenance/${id}`, { note }); setNote(""); })}>Add note</Button>
        </div>
      </section>

      <h2 className="mb-3 text-xl font-bold">History</h2>
      <ol className="space-y-3 border-l-2 border-line pl-5">
        {r.updates.map((u) => (
          <li key={u.id} className="relative text-sm">
            <span className="absolute -left-[27px] top-1.5 h-2.5 w-2.5 rounded-full bg-pine" />
            <p className="font-semibold">{u.status_to && u.status_to !== u.status_from ? `${u.status_to.replace("_", " ")}` : "Update"}
              <span className="ml-2 font-normal text-muted">{fmtDate(u.created_at.slice(0, 10))} · {u.author}</span></p>
            {u.note && <p className="mt-0.5 text-muted">{u.note}</p>}
          </li>
        ))}
      </ol>
    </div>
  );
}
