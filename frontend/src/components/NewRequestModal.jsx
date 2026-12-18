import { useEffect, useState } from "react";
import { get, post } from "../api";
import { CATEGORY_LABELS, PRIORITY_LABELS } from "../format";
import { Button, Modal, Notice, SelectField, Spinner, TextAreaField, TextField } from "./ui";

/** Owner logs a repair. The tenant is looked up from the unit's current tenancy, so the tenant can see it. */
export default function NewRequestModal({ unitId = null, onClose, onDone }) {
  const [units, setUnits] = useState(null);
  const [f, setF] = useState({ unit_id: unitId ?? "", category: "plumbing", title: "", description: "", priority: "medium" });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  useEffect(() => {
    if (!unitId) get("/api/units?per_page=100").then((d) => setUnits(d.items)).catch((e) => setError(e.message));
    else setUnits([]);
  }, [unitId]);

  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(""); setErrors({});
    try {
      const unit = Number(f.unit_id);
      const current = await get(`/api/tenancies?unit_id=${unit}&status=active&per_page=1`);
      const tenant_id = current.items[0]?.tenant_id ?? null;
      const d = await post("/api/maintenance", { ...f, unit_id: unit, tenant_id });
      onDone(d.request);
    } catch (err) {
      setErrors(err.fields || {});
      setError(Object.keys(err.fields || {}).length ? "Please correct the highlighted fields." : err.message);
    } finally { setBusy(false); }
  };

  return (
    <Modal title="Log a repair" onClose={onClose}>
      {!units ? <Spinner /> : (
        <form onSubmit={submit} className="space-y-4">
          {error && <Notice>{error}</Notice>}
          {!unitId && (
            <SelectField label="Unit" required value={f.unit_id} onChange={set("unit_id")} error={errors.unit_id}>
              <option value="">Choose a unit</option>
              {units.map((u) => <option key={u.id} value={u.id}>{u.property_name} · {u.label}</option>)}
            </SelectField>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField label="Category" value={f.category} onChange={set("category")} error={errors.category}>
              {Object.entries(CATEGORY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </SelectField>
            <SelectField label="Priority" value={f.priority} onChange={set("priority")} error={errors.priority}>
              {Object.entries(PRIORITY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </SelectField>
          </div>
          <TextField label="Title" required value={f.title} onChange={set("title")} error={errors.title} placeholder="Kitchen tap leaking" />
          <TextAreaField label="What is the problem?" required value={f.description} onChange={set("description")} error={errors.description} />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
            <Button busy={busy} disabled={!f.unit_id && !unitId}>Log repair</Button>
          </div>
        </form>
      )}
    </Modal>
  );
}
