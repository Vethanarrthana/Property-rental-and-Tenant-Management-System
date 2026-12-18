import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { get } from "../api";
import { EmptyState, Notice, Spinner } from "../components/ui";
import { fmtDate, inr } from "../format";
import { ExpiryBadge } from "./TenancyDetail";

const FILTERS = [
  ["status=active", "Active"],
  ["expiring_within=60", "Expiring in 60 days"],
  ["status=expired", "Expired"],
  ["status=renewed", "Renewed"],
  ["status=terminated", "Ended early"],
  ["", "All"],
];

export default function Agreements() {
  const [filter, setFilter] = useState(FILTERS[0][0]);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setData(null);
    get(`/api/agreements?per_page=100${filter ? `&${filter}` : ""}`).then(setData).catch((e) => setError(e.message));
  }, [filter]);

  return (
    <div>
      <h1 className="mb-6 text-3xl font-bold">Agreements</h1>
      <div className="mb-5 flex flex-wrap gap-2" role="group" aria-label="Filter agreements">
        {FILTERS.map(([v, l]) => (
          <button key={l} onClick={() => setFilter(v)} aria-pressed={filter === v}
            className={`rounded-md border px-3 py-1.5 text-sm font-semibold ${filter === v ? "border-pine bg-pine text-white" : "border-line bg-white hover:bg-slate-soft"}`}>{l}</button>
        ))}
      </div>
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && data.items.length === 0 && (
        <EmptyState art="documents" title="Nothing here" body={filter === "expiring_within=60" ? "No agreements end in the next 60 days." : "No agreements match this filter."} />
      )}
      {data && data.items.length > 0 && (
        <div className="surface overflow-x-auto">
          <table className="table-modern w-full min-w-[720px] text-left text-sm">
            <thead className="border-b border-line bg-slate-soft/60 text-muted">
              <tr>
                <th className="px-4 py-2 font-semibold">Tenant</th>
                <th className="px-4 py-2 font-semibold">Unit</th>
                <th className="px-4 py-2 font-semibold">Term</th>
                <th className="px-4 py-2 text-right font-semibold">Rent</th>
                <th className="px-4 py-2 font-semibold">Status</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((a) => (
                <tr key={a.id} className="border-b border-line last:border-0 hover:bg-slate-soft/40">
                  <td className="px-4 py-3 font-semibold"><Link className="hover:underline" to={`/tenancies/${a.tenancy_id}`}>{a.tenant_name}</Link></td>
                  <td className="px-4 py-3">{a.unit_label} <span className="text-muted">· {a.property_name}</span></td>
                  <td className="num px-4 py-3">{fmtDate(a.start_date)} to {fmtDate(a.end_date)}</td>
                  <td className="num px-4 py-3 text-right">{inr(a.monthly_rent)}</td>
                  <td className="px-4 py-3"><ExpiryBadge a={a} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
