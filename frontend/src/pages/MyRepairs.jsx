import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { get, post } from "../api";
import { PriorityTag, RequestStatus } from "../components/RequestStatus";
import { Button, EmptyState, Modal, Notice, SelectField, Spinner, TextAreaField, TextField } from "../components/ui";
import { CATEGORY_LABELS, PRIORITY_LABELS, fmtDate } from "../format";

function ReportModal({ onClose, onDone }) {
  const [f, setF] = useState({ category: "other", title: "", description: "", priority: "medium" });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(""); setErrors({});
    try { onDone((await post("/api/portal/maintenance", f)).request); }
    catch (err) { setErrors(err.fields || {}); setError(Object.keys(err.fields || {}).length ? "Please correct the highlighted fields." : err.message); }
    finally { setBusy(false); }
  };
  return (
    <Modal title="Report a problem" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField label="What kind of problem?" value={f.category} onChange={set("category")} error={errors.category}>
            {Object.entries(CATEGORY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </SelectField>
          <SelectField label="How urgent?" value={f.priority} onChange={set("priority")} error={errors.priority}>
            {Object.entries(PRIORITY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </SelectField>
        </div>
        <TextField label="Short title" required value={f.title} onChange={set("title")} error={errors.title} placeholder="Bathroom light not working" />
        <TextAreaField label="Describe the problem" required value={f.description} onChange={set("description")} error={errors.description}
          hint="When did it start? Is it getting worse?" />
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy}>Send to owner</Button></div>
      </form>
    </Modal>
  );
}

export function MyRepairsList() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const [reporting, setReporting] = useState(false);
  const load = useCallback(() => get("/api/portal/maintenance").then((d) => setItems(d.items)).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);
  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-bold">Repairs</h1>
        <Button onClick={() => setReporting(true)}>Report a problem</Button>
      </div>
      {error && <Notice>{error}</Notice>}
      {!items && !error && <Spinner />}
      {items && items.length === 0 && <EmptyState art="repairs" title="No problems reported" body="If something in your home needs fixing, report it here and track it until it is done." />}
      {items && items.length > 0 && (
        <ul className="surface divide-y divide-line overflow-hidden">
          {items.map((r) => (
            <li key={r.id}>
              <Link to={`/my-repairs/${r.id}`} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-slate-soft/60">
                <div>
                  <p className="font-semibold">{r.title}</p>
                  <p className="text-sm text-muted">{r.unit_label} · reported {fmtDate(r.created_at.slice(0, 10))}</p>
                </div>
                <div className="flex flex-col items-end gap-1"><RequestStatus status={r.status} /><PriorityTag priority={r.priority} /></div>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {reporting && <ReportModal onClose={() => setReporting(false)} onDone={() => { setReporting(false); load(); }} />}
    </div>
  );
}

const HISTORY_NOTE = { reopened: "Reopened" };

export function MyRepairDetail() {
  const { id } = useParams();
  const [r, setR] = useState(null);
  const [error, setError] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => get(`/api/portal/maintenance/${id}`).then((d) => setR(d.request)).catch((e) => setError(e.message)), [id]);
  useEffect(() => { load(); }, [load]);

  const confirm = async () => {
    setBusy(true); setError("");
    try { await post(`/api/portal/maintenance/${id}/confirm`); await load(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  const reopen = async () => {
    setBusy(true); setError("");
    try { await post(`/api/portal/maintenance/${id}/reopen`, { note: reason }); setReason(""); await load(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  if (error && !r) return <Notice>{error}</Notice>;
  if (!r) return <Spinner />;

  return (
    <div>
      <Link to="/my-repairs" className="text-sm font-semibold text-pine hover:underline">All repairs</Link>
      <div className="mt-2 mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold">{r.title}</h1>
          <p className="text-sm text-muted">{r.unit_label} · {CATEGORY_LABELS[r.category]}</p>
        </div>
        <div className="flex flex-col items-end gap-1"><RequestStatus status={r.status} /><PriorityTag priority={r.priority} /></div>
      </div>
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      <section className="mb-6 rounded-lg border border-line bg-white p-5">
        <p className="whitespace-pre-line text-sm">{r.description}</p>
        {r.vendor && <p className="mt-3 text-sm text-muted">Being handled by {r.vendor.name} ({r.vendor.trade}).</p>}
        {r.status === "resolved" && (
          <div className="mt-5 space-y-3 border-t border-line pt-4">
            <p className="font-semibold">Has the problem been fixed?</p>
            <div className="flex flex-wrap gap-2">
              <Button busy={busy} onClick={confirm}>Yes, it's fixed</Button>
            </div>
            <div className="space-y-2">
              <TextField label="Still not fixed? Tell your owner what is wrong" value={reason} onChange={(e) => setReason(e.target.value)} />
              <Button variant="secondary" busy={busy} disabled={reason.trim().length < 3} onClick={reopen}>Report still not fixed</Button>
            </div>
          </div>
        )}
        {r.status === "closed" && <p className="mt-4 text-sm text-pine-dark">Closed. Thank you for confirming.</p>}
      </section>

      <h2 className="mb-3 text-xl font-bold">Progress</h2>
      <ol className="space-y-3 border-l-2 border-line pl-5">
        {r.updates.map((u) => (
          <li key={u.id} className="relative text-sm">
            <span className="absolute -left-[27px] top-1.5 h-2.5 w-2.5 rounded-full bg-pine" />
            <p className="font-semibold">{HISTORY_NOTE[u.status_to] ?? (u.status_to ? u.status_to.replace("_", " ") : "Update")}
              <span className="ml-2 font-normal text-muted">{fmtDate(u.created_at.slice(0, 10))}</span></p>
            {u.note && <p className="mt-0.5 text-muted">{u.note}</p>}
          </li>
        ))}
      </ol>
    </div>
  );
}
