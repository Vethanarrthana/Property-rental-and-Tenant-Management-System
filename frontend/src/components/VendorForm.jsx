import { useState } from "react";
import { patch, post } from "../api";
import { Button, Modal, Notice, TextField } from "./ui";

export default function VendorForm({ vendor, onClose, onSaved }) {
  const editing = !!vendor;
  const [f, setF] = useState({ name: vendor?.name ?? "", phone: vendor?.phone ?? "", trade: vendor?.trade ?? "" });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(""); setErrors({});
    try { onSaved((editing ? await patch(`/api/vendors/${vendor.id}`, f) : await post("/api/vendors", f)).vendor); }
    catch (err) { setErrors(err.fields || {}); setError(Object.keys(err.fields || {}).length ? "Please correct the highlighted fields." : err.message); }
    finally { setBusy(false); }
  };
  return (
    <Modal title={editing ? "Edit vendor" : "Add vendor"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <TextField label="Name" required value={f.name} onChange={set("name")} error={errors.name} placeholder="Ravi Plumbing" />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Phone" type="tel" required value={f.phone} onChange={set("phone")} error={errors.phone} />
          <TextField label="Trade" required value={f.trade} onChange={set("trade")} error={errors.trade} placeholder="Plumber, electrician..." />
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy}>{editing ? "Save changes" : "Add vendor"}</Button>
        </div>
      </form>
    </Modal>
  );
}
