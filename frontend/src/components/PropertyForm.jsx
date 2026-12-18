import { useState } from "react";
import { patch, post } from "../api";
import { TYPE_LABELS } from "../format";
import { Button, Modal, Notice, SelectField, TextAreaField, TextField } from "./ui";

const SINGLE_UNIT_TYPES = ["house", "commercial"];

export default function PropertyForm({ property, onClose, onSaved }) {
  const editing = !!property;
  const [f, setF] = useState({
    name: property?.name ?? "", property_type: property?.property_type ?? "house",
    address_line: property?.address_line ?? "", city: property?.city ?? "", state: property?.state ?? "Tamil Nadu",
    pincode: property?.pincode ?? "", description: property?.description ?? "",
    bedrooms: 2, bathrooms: 1, monthly_rent: "", security_deposit: "",
  });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const singleUnit = !editing && SINGLE_UNIT_TYPES.includes(f.property_type);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError(""); setErrors({});
    const body = {
      name: f.name, property_type: f.property_type, address_line: f.address_line, city: f.city,
      state: f.state, pincode: f.pincode, description: f.description || null,
    };
    try {
      if (editing) {
        const d = await patch(`/api/properties/${property.id}`, body);
        onSaved(d.property);
      } else {
        if (singleUnit) {
          body.units = [{
            label: f.property_type === "house" ? "Whole house" : "Whole property",
            bedrooms: Number(f.bedrooms), bathrooms: Number(f.bathrooms),
            monthly_rent: f.monthly_rent, security_deposit: f.security_deposit || "0",
          }];
        }
        const d = await post("/api/properties", body);
        onSaved(d.property);
      }
    } catch (err) {
      setErrors(err.fields || {});
      setError(err.fields && Object.keys(err.fields).length ? "Please correct the highlighted fields." : err.message);
    } finally { setBusy(false); }
  };

  const unitErr = Array.isArray(errors.units) ? {} : errors.units?.[0] || {};

  return (
    <Modal title={editing ? "Edit property" : "Add property"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Property name" required value={f.name} onChange={set("name")} error={errors.name} placeholder="Green Villa" />
          <SelectField label="Type" value={f.property_type} onChange={set("property_type")} error={errors.property_type}>
            {Object.entries(TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </SelectField>
        </div>
        <TextField label="Address" required value={f.address_line} onChange={set("address_line")} error={errors.address_line} />
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField label="City" required value={f.city} onChange={set("city")} error={errors.city} />
          <TextField label="State" required value={f.state} onChange={set("state")} error={errors.state} />
          <TextField label="Pincode" required inputMode="numeric" maxLength={6} value={f.pincode} onChange={set("pincode")} error={errors.pincode} />
        </div>
        <TextAreaField label="Notes (optional)" value={f.description} onChange={set("description")} error={errors.description} />

        {singleUnit && (
          <fieldset className="space-y-4 rounded-md border border-line p-4">
            <legend className="px-1 text-sm font-semibold">Rent details</legend>
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField label="Monthly rent (₹)" type="number" min="0" step="0.01" required value={f.monthly_rent}
                onChange={set("monthly_rent")} error={unitErr.monthly_rent} />
              <TextField label="Security deposit (₹)" type="number" min="0" step="0.01" value={f.security_deposit}
                onChange={set("security_deposit")} error={unitErr.security_deposit} />
              <TextField label="Bedrooms" type="number" min="0" max="20" value={f.bedrooms} onChange={set("bedrooms")} error={unitErr.bedrooms} />
              <TextField label="Bathrooms" type="number" min="0" max="20" value={f.bathrooms} onChange={set("bathrooms")} error={unitErr.bathrooms} />
            </div>
          </fieldset>
        )}
        {!editing && !singleUnit && (
          <p className="text-sm text-muted">You will add each flat or room, with its own rent, on the next screen.</p>
        )}
        {Array.isArray(errors.units) && <Notice>{errors.units[0]}</Notice>}
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy}>{editing ? "Save changes" : "Add property"}</Button>
        </div>
      </form>
    </Modal>
  );
}
