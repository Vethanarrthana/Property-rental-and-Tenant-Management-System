import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { get } from "../api";
import { EmptyState, Notice, Spinner } from "../components/ui";
import { METHOD_LABELS, fmtDate, inr, monthIso } from "../format";

export default function Payments() {
  const [month, setMonth] = useState(monthIso());
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    setData(null);
    get(`/api/payments?month=${month}`).then(setData).catch((e) => setError(e.message));
  }, [month]);

  const exportUrl = `/api/payments/export?month=${month}`;
  const download = async () => {
    const token = JSON.parse(localStorage.getItem("rental.tokens") || "null")?.access_token;
    const res = await fetch(exportUrl, { headers: { Authorization: `Bearer ${token}` } });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = Object.assign(document.createElement("a"), { href: url, download: `payments-${month}.csv` });
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div>
      <Link to="/rent" className="text-sm font-semibold text-pine hover:underline">Rent</Link>
      <div className="mt-2 mb-6 flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-3xl font-bold">Payments</h1>
        <div className="flex flex-wrap items-center gap-2">
          <input type="month" aria-label="Month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)}
            className="min-h-10 rounded-md border border-line bg-white px-3 text-sm" />
          <button onClick={download} className="min-h-10 rounded-md border border-line bg-white px-4 text-sm font-semibold hover:bg-slate-soft">Download CSV</button>
        </div>
      </div>
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && (
        <>
          <p className="mb-3 text-sm text-muted">
            {data.items.length} payment{data.items.length === 1 ? "" : "s"} · total <span className="num font-semibold text-ink">{inr(data.total_amount)}</span>
          </p>
          {data.items.length === 0 && <EmptyState art="rent" title="No payments this month" body="Recorded payments appear here." />}
          {data.items.length > 0 && (
            <div className="surface overflow-x-auto">
              <table className="table-modern w-full min-w-[680px] text-left text-sm">
                <thead className="border-b border-line bg-slate-soft/60 text-muted">
                  <tr>
                    <th className="px-4 py-2 font-semibold">Receipt</th>
                    <th className="px-4 py-2 font-semibold">Date</th>
                    <th className="px-4 py-2 font-semibold">Tenant</th>
                    <th className="px-4 py-2 font-semibold">Method</th>
                    <th className="px-4 py-2 text-right font-semibold">Amount</th>
                    <th className="px-4 py-2 text-right font-semibold">Applied</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((p) => (
                    <tr key={p.id} className="border-b border-line last:border-0 hover:bg-slate-soft/40">
                      <td className="px-4 py-3"><Link className="num font-semibold text-pine hover:underline" to={`/payments/${p.id}/receipt`}>{p.receipt_number}</Link></td>
                      <td className="num px-4 py-3">{fmtDate(p.paid_on)}</td>
                      <td className="px-4 py-3">{p.tenant_name}<p className="text-xs text-muted">{p.unit_label} · {p.property_name}</p></td>
                      <td className="px-4 py-3">{METHOD_LABELS[p.method]}{p.reference && <p className="text-xs text-muted">{p.reference}</p>}</td>
                      <td className="num px-4 py-3 text-right font-semibold">{inr(p.amount)}</td>
                      <td className="num px-4 py-3 text-right text-muted">{inr(p.applied)}{Number(p.unapplied) > 0 && <p className="text-xs">{inr(p.unapplied)} credit</p>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
