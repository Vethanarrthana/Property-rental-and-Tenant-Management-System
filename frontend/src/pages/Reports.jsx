import { useEffect, useState } from "react";
import { get, post } from "../api";
import { Button, EmptyState, Modal, Notice, SelectField, Spinner, TextField } from "../components/ui";
import { EXPENSE_LABELS, fmtDate, inr, monthIso } from "../format";

const TABS = [["income", "Income by property"], ["arrears", "Who owes rent"], ["expenses", "Expenses"]];

function downloadCsv(path, filename) {
  const token = JSON.parse(localStorage.getItem("rental.tokens") || "null")?.access_token;
  return fetch(path, { headers: { Authorization: `Bearer ${token}` } })
    .then((r) => r.blob())
    .then((blob) => {
      const url = URL.createObjectURL(blob);
      Object.assign(document.createElement("a"), { href: url, download: filename }).click();
      URL.revokeObjectURL(url);
    });
}

function MonthRange() {
  const [from, setFrom] = useState(monthIso(new Date(new Date().getFullYear(), 0, 1)));
  const [to, setTo] = useState(monthIso());
  return { from, to, set: { from: setFrom, to: setTo }, query: `from=${from}&to=${to}` };
}

function Income() {
  const range = MonthRange();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    setData(null);
    get(`/api/reports/property-income?${range.query}`).then(setData).catch((e) => setError(e.message));
  }, [range.query]);
  return (
    <>
      <div className="mb-5 flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium">From<input type="month" value={range.from} onChange={(e) => e.target.value && range.set.from(e.target.value)}
          className="mt-1 block min-h-10 rounded-md border border-line bg-white px-3 text-sm" /></label>
        <label className="text-sm font-medium">To<input type="month" value={range.to} onChange={(e) => e.target.value && range.set.to(e.target.value)}
          className="mt-1 block min-h-10 rounded-md border border-line bg-white px-3 text-sm" /></label>
        <Button variant="secondary" onClick={() => downloadCsv(`/api/reports/property-income.csv?${range.query}`, `property-income-${range.from}-${range.to}.csv`)}>Download CSV</Button>
      </div>
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && (
        <>
          <p className="mb-3 text-sm text-muted">Collected excludes deposit adjustments, which are not new cash. Expenses are the costs recorded in the same months.</p>
          <div className="surface overflow-x-auto">
            <table className="table-modern w-full min-w-[520px] text-left text-sm">
              <thead className="border-b border-line bg-slate-soft/60 text-muted">
                <tr><th className="px-4 py-2 font-semibold">Property</th><th className="px-4 py-2 text-right font-semibold">Collected</th>
                  <th className="px-4 py-2 text-right font-semibold">Expenses</th><th className="px-4 py-2 text-right font-semibold">Net</th></tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.property_id} className="border-b border-line last:border-0">
                    <td className="px-4 py-3 font-semibold">{r.property}</td>
                    <td className="num px-4 py-3 text-right">{inr(r.collected)}</td>
                    <td className="num px-4 py-3 text-right">{inr(r.expenses)}</td>
                    <td className={`num px-4 py-3 text-right font-semibold ${Number(r.net) < 0 ? "text-danger" : ""}`}>{inr(r.net)}</td>
                  </tr>
                ))}
                <tr className="bg-slate-soft/60 font-bold">
                  <td className="px-4 py-3">Total</td>
                  <td className="num px-4 py-3 text-right">{inr(data.totals.collected)}</td>
                  <td className="num px-4 py-3 text-right">{inr(data.totals.expenses)}</td>
                  <td className="num px-4 py-3 text-right">{inr(data.totals.net)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}

function Arrears() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { get("/api/reports/arrears").then(setData).catch((e) => setError(e.message)); }, []);
  return (
    <>
      <div className="mb-5 flex justify-end">
        <Button variant="secondary" onClick={() => downloadCsv("/api/reports/arrears.csv", "arrears.csv")}>Download CSV</Button>
      </div>
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && data.items.length === 0 && <EmptyState art="documents" title="Nobody owes rent" body="Every charge that has passed its due date is paid." />}
      {data && data.items.length > 0 && (
        <div className="surface overflow-x-auto">
          <table className="table-modern w-full min-w-[620px] text-left text-sm">
            <thead className="border-b border-line bg-slate-soft/60 text-muted">
              <tr><th className="px-4 py-2 font-semibold">Tenant</th><th className="px-4 py-2 font-semibold">Home</th>
                <th className="px-4 py-2 font-semibold">Oldest due</th><th className="px-4 py-2 text-right font-semibold">Days overdue</th>
                <th className="px-4 py-2 text-right font-semibold">Owed</th></tr>
            </thead>
            <tbody>
              {data.items.map((r) => (
                <tr key={r.tenancy_id} className="border-b border-line last:border-0">
                  <td className="px-4 py-3"><p className="font-semibold">{r.tenant_name}</p><p className="num text-xs text-muted">{r.phone}</p></td>
                  <td className="px-4 py-3">{r.unit_label} <span className="text-muted">· {r.property_name}</span></td>
                  <td className="num px-4 py-3">{fmtDate(r.oldest_due)}</td>
                  <td className="num px-4 py-3 text-right">{r.max_days_overdue}</td>
                  <td className="num px-4 py-3 text-right font-bold text-danger">{inr(r.owed)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function AddExpense({ properties, onClose, onDone }) {
  const [f, setF] = useState({ property_id: properties[0]?.id ?? "", category: "utilities", amount: "", spent_on: monthIso() + "-01", note: "" });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(""); setErrors({});
    try { await post("/api/expenses", { ...f, property_id: Number(f.property_id), note: f.note || null }); onDone(); }
    catch (err) { setErrors(err.fields || {}); setError(Object.keys(err.fields || {}).length ? "Please correct the highlighted fields." : err.message); }
    finally { setBusy(false); }
  };
  return (
    <Modal title="Add an expense" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <SelectField label="Property" required value={f.property_id} onChange={set("property_id")} error={errors.property_id}>
          {properties.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </SelectField>
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField label="Category" value={f.category} onChange={set("category")} error={errors.category}>
            {Object.entries(EXPENSE_LABELS).filter(([k]) => k !== "maintenance").map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </SelectField>
          <TextField label="Amount (₹)" type="number" min="0.01" step="0.01" required value={f.amount} onChange={set("amount")} error={errors.amount} />
          <TextField label="Date spent" type="date" required value={f.spent_on} onChange={set("spent_on")} error={errors.spent_on} />
          <TextField label="Note (optional)" value={f.note} onChange={set("note")} error={errors.note} />
        </div>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy}>Save expense</Button></div>
      </form>
    </Modal>
  );
}

function Expenses() {
  const range = MonthRange();
  const [data, setData] = useState(null);
  const [properties, setProperties] = useState([]);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const load = () => {
    setData(null);
    get(`/api/expenses?per_page=100&${range.query}`).then(setData).catch((e) => setError(e.message));
  };
  useEffect(() => { load(); }, [range.query]);
  useEffect(() => { get("/api/properties?per_page=100").then((d) => setProperties(d.items)).catch(() => {}); }, []);

  return (
    <>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm font-medium">From<input type="month" value={range.from} onChange={(e) => e.target.value && range.set.from(e.target.value)}
            className="mt-1 block min-h-10 rounded-md border border-line bg-white px-3 text-sm" /></label>
          <label className="text-sm font-medium">To<input type="month" value={range.to} onChange={(e) => e.target.value && range.set.to(e.target.value)}
            className="mt-1 block min-h-10 rounded-md border border-line bg-white px-3 text-sm" /></label>
        </div>
        <Button onClick={() => setAdding(true)} disabled={properties.length === 0}>Add expense</Button>
      </div>
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && (
        <>
          <p className="mb-3 text-sm text-muted">{data.total} item{data.total === 1 ? "" : "s"} · total <span className="num font-semibold text-ink">{inr(data.total_amount)}</span></p>
          {data.items.length === 0 && <EmptyState art="documents" title="No expenses in this period" body="Record property tax, utilities, insurance and other costs here. Repair costs are added automatically." />}
          {data.items.length > 0 && (
            <ul className="surface divide-y divide-line overflow-hidden">
              {data.items.map((e) => (
                <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
                  <div>
                    <p className="font-semibold">{EXPENSE_LABELS[e.category]} <span className="font-normal text-muted">· {e.property_name}{e.unit_label ? ` · ${e.unit_label}` : ""}</span></p>
                    <p className="text-muted">{fmtDate(e.spent_on)}{e.note ? ` · ${e.note}` : ""}{e.is_from_repair ? " · from a repair" : ""}</p>
                  </div>
                  <span className="num font-semibold">{inr(e.amount)}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      {adding && <AddExpense properties={properties} onClose={() => setAdding(false)} onDone={() => { setAdding(false); load(); }} />}
    </>
  );
}

export default function Reports() {
  const [tab, setTab] = useState("income");
  return (
    <div>
      <h1 className="mb-6 text-3xl font-bold">Reports</h1>
      <div className="mb-6 inline-flex flex-wrap rounded-md border border-line bg-white p-0.5" role="group" aria-label="Report">
        {TABS.map(([v, l]) => (
          <button key={v} onClick={() => setTab(v)} aria-pressed={tab === v}
            className={`rounded px-3 py-1.5 text-sm font-semibold ${tab === v ? "bg-pine text-white" : "text-ink hover:bg-slate-soft"}`}>{l}</button>
        ))}
      </div>
      {tab === "income" && <Income />}
      {tab === "arrears" && <Arrears />}
      {tab === "expenses" && <Expenses />}
    </div>
  );
}
