import { useEffect, useState } from "react";
import { get, post } from "../api";
import { Button, Modal, Notice, TextAreaField } from "./ui";
import { DEPOSIT_KIND, DEPOSIT_STATUS, fmtDate, inr } from "../format";

/** Read-only deposit view for a tenant, with the ability to dispute a proposed deduction. */
export default function TenantDeposit({ tenancyId }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [disputing, setDisputing] = useState(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => get(`/api/portal/tenancies/${tenancyId}/deposit`).then(setData).catch((e) => setError(e.message));
  useEffect(() => { load(); }, [tenancyId]);

  const dispute = async () => {
    setBusy(true); setError("");
    try { await post(`/api/portal/deposit-transactions/${disputing.id}/dispute`, { reason }); setDisputing(null); setReason(""); load(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  if (!data) return error ? <Notice>{error}</Notice> : null;
  const s = data.summary;
  return (
    <section className="mt-4 rounded-md border border-line p-4">
      <h3 className="font-bold">Security deposit</h3>
      <dl className="mt-2 grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
        <div><dt className="text-xs text-muted">Paid to owner</dt><dd className="num font-semibold">{inr(s.received)}</dd></div>
        <div><dt className="text-xs text-muted">Held now</dt><dd className="num font-semibold">{inr(s.held)}</dd></div>
        <div><dt className="text-xs text-muted">Refunded</dt><dd className="num font-semibold">{inr(s.refunded)}</dd></div>
      </dl>
      {error && <div className="mt-3"><Notice>{error}</Notice></div>}
      {data.transactions.length > 0 && (
        <ul className="mt-3 divide-y divide-line">
          {data.transactions.map((t) => (
            <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
              <div>
                <p className="font-semibold">{DEPOSIT_KIND[t.kind]} · <span className="num">{inr(t.amount)}</span>
                  <span className="ml-2 text-xs text-muted">{DEPOSIT_STATUS[t.status]}</span></p>
                <p className="text-muted">{t.reason} · recorded {fmtDate(t.created_at.slice(0, 10))}</p>
              </div>
              {t.status === "proposed" && t.kind === "deduction" && (
                <Button variant="secondary" className="min-h-8" onClick={() => setDisputing(t)}>Dispute</Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {disputing && (
        <Modal title="Dispute this deduction" onClose={() => setDisputing(null)}>
          <div className="space-y-4">
            <p className="text-sm">Tell your owner why you disagree with {inr(disputing.amount)} ({disputing.reason}).</p>
            <TextAreaField label="Your reason" value={reason} onChange={(e) => setReason(e.target.value)} />
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setDisputing(null)}>Cancel</Button>
              <Button busy={busy} disabled={reason.trim().length < 5} onClick={dispute}>Send dispute</Button>
            </div>
          </div>
        </Modal>
      )}
    </section>
  );
}
