import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { get } from "../api";
import { Button, Notice, Spinner } from "../components/ui";
import { METHOD_LABELS, fmtDate, inr } from "../format";

/** Printable receipt. Owners open /payments/:id/receipt; tenants open /my-receipts/:id. */
export default function Receipt() {
  const { id } = useParams();
  const { pathname } = useLocation();
  const base = pathname.startsWith("/my-receipts") ? "/api/portal" : "/api";
  const [r, setR] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    get(`${base}/payments/${id}/receipt`).then((d) => setR(d.receipt)).catch((e) => setError(e.message));
  }, [id, base]);

  if (error) return <Notice>{error}</Notice>;
  if (!r) return <Spinner />;

  const row = "flex justify-between gap-4 border-b border-line py-2 text-sm";
  return (
    <div className="mx-auto max-w-xl">
      <div className="mb-4 flex items-center justify-between print:hidden">
        <Link to={base === "/api" ? "/payments" : "/my-home"} className="text-sm font-semibold text-pine hover:underline">Back</Link>
        <Button variant="secondary" onClick={() => window.print()}>Print</Button>
      </div>
      <article className="rounded-lg border border-line bg-white p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <p className="font-display text-xl font-bold text-pine">Payment receipt</p>
            <p className="num text-sm text-muted">{r.receipt_number}</p>
          </div>
          {r.is_void && <span className="rounded bg-danger-soft px-2 py-1 text-sm font-semibold text-danger">VOID</span>}
        </div>
        {r.is_void && <p className="mt-3 text-sm text-danger">Voided on record: {r.void_reason}</p>}
        <dl className="mt-6">
          <div className={row}><dt className="text-muted">Received from</dt><dd className="font-semibold">{r.tenant.name}</dd></div>
          <div className={row}><dt className="text-muted">Property</dt><dd className="text-right">{r.unit.property_name}, {r.unit.label}</dd></div>
          <div className={row}><dt className="text-muted">Address</dt><dd className="text-right">{r.unit.address}</dd></div>
          <div className={row}><dt className="text-muted">Date</dt><dd className="num">{fmtDate(r.paid_on)}</dd></div>
          <div className={row}><dt className="text-muted">Method</dt><dd>{METHOD_LABELS[r.method]}{r.reference ? ` · ${r.reference}` : ""}</dd></div>
        </dl>
        <p className="mt-6 text-sm font-semibold">Applied to</p>
        <ul className="mt-2 text-sm">
          {r.applied_to.length === 0 && <li className="py-1 text-muted">Held as advance credit</li>}
          {r.applied_to.map((a, i) => (
            <li key={i} className={row}><span>{a.description}</span><span className="num">{inr(a.amount)}</span></li>
          ))}
        </ul>
        {Number(r.advance_credit) > 0 && (
          <p className="mt-2 text-sm text-muted">Advance credit {inr(r.advance_credit)} will be used against future rent.</p>
        )}
        <div className="mt-6 flex items-baseline justify-between border-t-2 border-ink pt-3">
          <span className="font-semibold">Amount received</span>
          <span className="num font-display text-2xl font-bold">{inr(r.amount)}</span>
        </div>
        <p className="mt-6 text-xs text-muted">
          Received by {r.owner.name}{r.owner.phone ? ` · ${r.owner.phone}` : ""}. Balance still outstanding on this tenancy: {inr(r.outstanding_now)}.
        </p>
      </article>
    </div>
  );
}
