import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { get, post } from "../api";
import PropertyForm from "../components/PropertyForm";
import MoveInModal from "../components/MoveInModal";
import UnitForm from "../components/UnitForm";
import { Button, EmptyState, Modal, Notice, Spinner, StatusBadge, UnitStrip } from "../components/ui";
import { FACILITY_LABELS, TYPE_LABELS, inr } from "../format";
import { PROPERTY_ART } from "../art/illustrations";

export default function PropertyDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const [moveIn, setMoveIn] = useState(null);
  const [p, setP] = useState(null);
  const [error, setError] = useState("");
  const [notFound, setNotFound] = useState(false);
  const [editingProperty, setEditingProperty] = useState(false);
  const [unitForm, setUnitForm] = useState(null); // null | {} (new) | unit (edit)
  const [confirm, setConfirm] = useState(null); // {title, body, run}
  const [actionError, setActionError] = useState("");

  const load = useCallback(async () => {
    try { setP((await get(`/api/properties/${id}`)).property); }
    catch (e) { e.status === 404 ? setNotFound(true) : setError(e.message); }
  }, [id]);
  useEffect(() => { load(); }, [load]);

  const run = async (fn) => {
    setActionError("");
    try { await fn(); setConfirm(null); await load(); }
    catch (e) { setConfirm(null); setActionError(e.message); }
  };

  if (notFound) return <EmptyState art="properties" title="Property not found" body="It may have been removed or belongs to another account."
    action={<Link to="/properties" className="font-semibold text-pine">Back to properties</Link>} />;
  if (error) return <Notice>{error}</Notice>;
  if (!p) return <Spinner />;

  const unitsLabel = p.property_type === "pg" ? "Rooms" : p.property_type === "apartment_building" ? "Flats" : "Units";

  return (
    <div>
      <Link to="/properties" className="text-sm font-semibold text-pine hover:underline">All properties</Link>
      <div className="surface mt-3 mb-6 grid items-center gap-5 overflow-hidden p-0 md:grid-cols-[260px_1fr]">
        {(() => { const Art = PROPERTY_ART[p.property_type] || PROPERTY_ART.house; return <div className="h-full min-h-[10rem] bg-sky"><Art className="h-full w-full" /></div>; })()}
        <div className="flex flex-wrap items-start justify-between gap-3 p-6">
        <div>
          <p className="eyebrow mb-1">{TYPE_LABELS[p.property_type]}</p>
          <h1 className="text-3xl font-bold">{p.name}</h1>
          <p className="text-sm text-muted">{p.address_line}, {p.city}, {p.state} {p.pincode} · {TYPE_LABELS[p.property_type]}</p>
          {p.description && <p className="mt-2 max-w-prose text-sm">{p.description}</p>}
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => setEditingProperty(true)}>Edit</Button>
          {p.is_archived
            ? <Button variant="secondary" onClick={() => run(() => post(`/api/properties/${p.id}/restore`))}>Restore</Button>
            : <Button variant="danger" onClick={() => setConfirm({
                title: "Archive this property?",
                body: "It will be hidden from your lists. Records are kept and you can restore it later.",
                run: () => post(`/api/properties/${p.id}/archive`),
              })}>Archive</Button>}
        </div>
        </div>
      </div>

      {p.is_archived && <div className="mb-4"><Notice tone="info">This property is archived. Restore it to add units or tenants.</Notice></div>}
      {actionError && <div className="mb-4"><Notice>{actionError}</Notice></div>}

      <section className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-white p-4">
        <UnitStrip units={p.units} total={p.unit_count} occupied={p.occupied_count} />
        <p className="num text-sm text-muted">{p.unit_count ? `${p.occupied_count} of ${p.unit_count} occupied` : "No units yet"}</p>
      </section>

      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-xl font-bold">{unitsLabel}</h2>
        {!p.is_archived && <Button onClick={() => setUnitForm({})}>Add {p.property_type === "pg" ? "room" : p.property_type === "apartment_building" ? "flat" : "unit"}</Button>}
      </div>

      {p.units.length === 0 ? (
        <EmptyState art="properties" title="No units added" body="Add each rentable flat, room or house with its monthly rent and deposit."
          action={!p.is_archived && <Button onClick={() => setUnitForm({})}>Add unit</Button>} />
      ) : (
        <div className="surface overflow-x-auto">
          <table className="table-modern w-full min-w-[640px] text-left text-sm">
            <thead className="border-b border-line bg-slate-soft/60 text-muted">
              <tr>
                <th className="px-4 py-2 font-semibold">Unit</th>
                <th className="px-4 py-2 font-semibold">Rooms</th>
                <th className="px-4 py-2 text-right font-semibold">Rent / month</th>
                <th className="px-4 py-2 text-right font-semibold">Deposit</th>
                <th className="px-4 py-2 font-semibold">Status</th>
                <th className="px-4 py-2"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {p.units.map((u) => (
                <tr key={u.id} className="border-b border-line last:border-0">
                  <td className="px-4 py-3">
                    <p className="font-semibold">{u.label}</p>
                    {u.facilities.length > 0 && <p className="text-xs text-muted">{u.facilities.map((k) => FACILITY_LABELS[k]).join(", ")}</p>}
                  </td>
                  <td className="num px-4 py-3">{u.bedrooms} bed · {u.bathrooms} bath{u.area_sqft ? ` · ${u.area_sqft} sq ft` : ""}</td>
                  <td className="num px-4 py-3 text-right font-semibold">{inr(u.monthly_rent)}</td>
                  <td className="num px-4 py-3 text-right">{inr(u.security_deposit)}</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={u.status} />
                    {u.current_tenancy && (
                      <Link to={`/tenancies/${u.current_tenancy.tenancy_id}`} className="mt-1 block text-xs font-semibold text-pine hover:underline">
                        {u.current_tenancy.tenant_name}
                      </Link>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    {!p.is_archived && <>
                      {u.status === "available" && <Button variant="ghost" className="min-h-8 px-2" onClick={() => setMoveIn(u)}>Assign tenant</Button>}
                      <Button variant="ghost" className="min-h-8 px-2" onClick={() => setUnitForm(u)}>Edit</Button>
                      <Button variant="ghost" className="min-h-8 px-2 text-danger hover:bg-danger-soft" onClick={() => setConfirm({
                        title: `Archive ${u.label}?`,
                        body: "It will no longer appear in your unit list. Occupied units cannot be archived.",
                        run: () => post(`/api/units/${u.id}/archive`),
                      })}>Archive</Button>
                    </>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {editingProperty && <PropertyForm property={p} onClose={() => setEditingProperty(false)}
        onSaved={() => { setEditingProperty(false); load(); }} />}
      {unitForm && <UnitForm propertyId={p.id} unit={unitForm.id ? unitForm : null} onClose={() => setUnitForm(null)}
        onSaved={() => { setUnitForm(null); load(); }} />}
      {moveIn && <MoveInModal unit={moveIn} onClose={() => setMoveIn(null)} onDone={(ten) => nav(`/tenancies/${ten.id}`)} />}
      {confirm && (
        <Modal title={confirm.title} onClose={() => setConfirm(null)}>
          <p className="text-sm">{confirm.body}</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setConfirm(null)}>Cancel</Button>
            <Button variant="danger" onClick={() => run(confirm.run)}>Archive</Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
