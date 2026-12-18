import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { get, post } from "../api";
import MoveInModal from "../components/MoveInModal";
import TenantForm from "../components/TenantForm";
import { Button, EmptyState, Modal, Notice, Spinner } from "../components/ui";
import { fmtDate } from "../format";

export default function TenantDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const [t, setT] = useState(null);
  const [error, setError] = useState("");
  const [notFound, setNotFound] = useState(false);
  const [editing, setEditing] = useState(false);
  const [movingIn, setMovingIn] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [invite, setInvite] = useState(null);
  const [copied, setCopied] = useState(false);
  const [actionError, setActionError] = useState("");

  const load = useCallback(async () => {
    try { setT((await get(`/api/tenants/${id}`)).tenant); }
    catch (e) { e.status === 404 ? setNotFound(true) : setError(e.message); }
  }, [id]);
  useEffect(() => { load(); }, [load]);

  const act = async (fn) => { setActionError(""); try { await fn(); await load(); } catch (e) { setActionError(e.message); } };
  const makeInvite = () => act(async () => { setInvite(await post(`/api/tenants/${id}/invite`)); setCopied(false); });
  const copy = async () => { await navigator.clipboard.writeText(invite.invite_url); setCopied(true); };

  if (notFound) return <EmptyState art="tenants" title="Tenant not found" action={<Link to="/tenants" className="font-semibold text-pine">Back to tenants</Link>} />;
  if (error) return <Notice>{error}</Notice>;
  if (!t) return <Spinner />;

  const message = invite && encodeURIComponent(`Hello ${t.full_name}, please create your tenant account here: ${invite.invite_url}`);

  return (
    <div>
      <Link to="/tenants" className="text-sm font-semibold text-pine hover:underline">All tenants</Link>
      <div className="mt-2 mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold">{t.full_name}</h1>
          <p className="num text-sm text-muted">{t.phone}{t.email ? ` · ${t.email}` : ""}</p>
          {t.emergency_contact_name && <p className="mt-1 text-sm text-muted">Emergency: {t.emergency_contact_name} {t.emergency_contact_phone}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {!t.is_archived && <Button onClick={() => setMovingIn(true)}>Move in to a unit</Button>}
          <Button variant="secondary" onClick={() => setEditing(true)}>Edit</Button>
          {t.is_archived
            ? <Button variant="secondary" onClick={() => act(() => post(`/api/tenants/${id}/restore`))}>Restore</Button>
            : <Button variant="danger" onClick={() => setConfirmArchive(true)}>Archive</Button>}
        </div>
      </div>

      {actionError && <div className="mb-4"><Notice>{actionError}</Notice></div>}
      {t.is_archived && <div className="mb-4"><Notice tone="info">This tenant is archived.</Notice></div>}

      {!t.is_archived && (
        <section className="mb-6 rounded-lg border border-line bg-white p-4">
          <h2 className="text-lg font-bold">Online access</h2>
          {t.has_account ? (
            <p className="mt-1 text-sm text-muted">This tenant has an account and can see their own tenancy and agreement.</p>
          ) : (
            <>
              <p className="mt-1 text-sm text-muted">Send a one-time link so the tenant can create an account. It expires in 7 days.</p>
              <div className="mt-3"><Button variant="secondary" onClick={makeInvite}>{t.invite_pending ? "Create a new link" : "Create invite link"}</Button></div>
              {invite && (
                <div className="mt-3 space-y-2 rounded-md bg-pine-soft p-3">
                  <p className="text-sm font-semibold text-pine-dark">Copy this link now. It is shown only once.</p>
                  <input readOnly value={invite.invite_url} onFocus={(e) => e.target.select()} aria-label="Invite link"
                    className="w-full rounded border border-line bg-white px-2 py-1.5 text-xs" />
                  <div className="flex flex-wrap items-center gap-2">
                    <Button variant="secondary" className="min-h-8" onClick={copy}>{copied ? "Copied" : "Copy link"}</Button>
                    <a href={`https://wa.me/?text=${message}`} target="_blank" rel="noreferrer" className="text-sm font-semibold text-pine hover:underline">Share on WhatsApp</a>
                    {invite.emailed && <span className="text-sm text-pine-dark">Also emailed to {t.email}</span>}
                  </div>
                </div>
              )}
            </>
          )}
        </section>
      )}

      <h2 className="mb-3 text-xl font-bold">Tenancy history</h2>
      {t.tenancies.length === 0 ? (
        <EmptyState art="tenants" title="Not renting yet" body="Move this tenant into an available unit to create their agreement." />
      ) : (
        <ul className="surface divide-y divide-line overflow-hidden">
          {t.tenancies.map((x) => (
            <li key={x.id}>
              <Link to={`/tenancies/${x.id}`} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 hover:bg-slate-soft/60">
                <div>
                  <p className="font-semibold">{x.unit.label} <span className="font-normal text-muted">· {x.unit.property_name}</span></p>
                  <p className="text-sm text-muted">{fmtDate(x.move_in_date)} to {x.move_out_date ? fmtDate(x.move_out_date) : "present"}</p>
                </div>
                <span className={`rounded px-2 py-0.5 text-xs font-semibold ${x.status === "active" ? "bg-pine-soft text-pine-dark" : "bg-slate-soft"}`}>
                  {x.status === "active" ? "Current" : "Ended"}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {editing && <TenantForm tenant={t} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); load(); }} />}
      {movingIn && <MoveInModal tenant={t} onClose={() => setMovingIn(false)} onDone={(ten) => nav(`/tenancies/${ten.id}`)} />}
      {confirmArchive && (
        <Modal title="Archive this tenant?" onClose={() => setConfirmArchive(false)}>
          <p className="text-sm">They will be hidden from your lists. Their history is kept. A tenant who currently rents a unit cannot be archived.</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setConfirmArchive(false)}>Cancel</Button>
            <Button variant="danger" onClick={() => { setConfirmArchive(false); act(() => post(`/api/tenants/${id}/archive`)); }}>Archive</Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
