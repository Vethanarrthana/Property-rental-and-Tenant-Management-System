import { useState } from "react";
import { patch, post } from "../api";
import { FACILITY_LABELS } from "../format";
import { Button, Modal, Notice, SelectField, TextField } from "./ui";

export default function UnitForm({ propertyId, unit, onClose, onSaved }) {
  const editing = !!unit;
  const [f, setF] = useState({
    label: unit?.label ?? "", bedrooms: unit?.bedrooms ?? 1, bathrooms: unit?.bathrooms ?? 1,
    area_sqft: unit?.area_sqft ?? "", monthly_rent: unit?.monthly_rent ?? "",
    security_deposit: unit?.security_deposit ?? "", facilities: unit?.facilities ?? [],
    status: unit?.status ?? "available",
  });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const toggle = (k) =>
    setF({ ...f, facilities: f.facilities.includes(k) ? f.facilities.filter((x) => x !== k) : [...f.facilities, k] });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError(""); setErrors({});
    const body = {
      label: f.label, bedrooms: Number(f.bedrooms), bathrooms: Number(f.bathrooms),
      area_sqft: f.area_sqft === "" ? null : Number(f.area_sqft),
      monthly_rent: f.monthly_rent, security_deposit: f.security_deposit === "" ? "0" : f.security_deposit,
      facilities: f.facilities,
    };
    if (editing && unit.status !== "occupied") body.status = f.status;
    try {
      const d = editing ? await patch(`/api/units/${unit.id}`, body) : await post(`/api/properties/${propertyId}/units`, body);
      onSaved(d.unit);
    } catch (err) {
      setErrors(err.fields || {});
      setError(err.fields && Object.keys(err.fields).length ? "Please correct the highlighted fields." : err.message);
    } finally { setBusy(false); }
  };

  return (
    <Modal title={editing ? `Edit ${unit.label}` : "Add unit"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <TextField label="Unit name" required value={f.label} onChange={set("label")} error={errors.label} placeholder="Flat 2B" />
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField label="Bedrooms" type="number" min="0" max="20" value={f.bedrooms} onChange={set("bedrooms")} error={errors.bedrooms} />
          <TextField label="Bathrooms" type="number" min="0" max="20" value={f.bathrooms} onChange={set("bathrooms")} error={errors.bathrooms} />
          <TextField label="Area (sq ft)" type="number" min="1" value={f.area_sqft} onChange={set("area_sqft")} error={errors.area_sqft} />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Monthly rent (₹)" type="number" min="0" step="0.01" required value={f.monthly_rent}
            onChange={set("monthly_rent")} error={errors.monthly_rent} />
          <TextField label="Security deposit (₹)" type="number" min="0" step="0.01" value={f.security_deposit}
            onChange={set("security_deposit")} error={errors.security_deposit} />
        </div>
        <fieldset>
          <legend className="mb-1 text-sm font-medium">Facilities</legend>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {Object.entries(FACILITY_LABELS).map(([k, v]) => (
              <label key={k} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={f.facilities.includes(k)} onChange={() => toggle(k)} className="h-4 w-4 accent-pine" /> {v}
              </label>
            ))}
          </div>
        </fieldset>
        {editing && unit.status !== "occupied" && (
          <SelectField label="Status" value={f.status} onChange={set("status")} error={errors.status}>
            <option value="available">Available</option>
            <option value="maintenance">Under maintenance</option>
          </SelectField>
        )}
        {editing && unit.status === "occupied" && (
          <Notice tone="info">This unit is occupied. Its status changes when the tenancy ends. Rent changes here apply to new agreements only.</Notice>
        )}
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy}>{editing ? "Save changes" : "Add unit"}</Button>
        </div>
      </form>
    </Modal>
  );
}
