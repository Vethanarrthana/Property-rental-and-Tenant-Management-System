import { useState } from "react";
import { patch, post } from "../api";
import { Button, Modal, Notice, TextField } from "./ui";

export default function TenantForm({ tenant, onClose, onSaved }) {
  const editing = !!tenant;
  const [f, setF] = useState({
    full_name: tenant?.full_name ?? "", phone: tenant?.phone ?? "", email: tenant?.email ?? "",
    emergency_contact_name: tenant?.emergency_contact_name ?? "", emergency_contact_phone: tenant?.emergency_contact_phone ?? "",
  });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError(""); setErrors({});
    try {
      const d = editing ? await patch(`/api/tenants/${tenant.id}`, f) : await post("/api/tenants", f);
      onSaved(d.tenant);
    } catch (err) {
      setErrors(err.fields || {});
      setError(Object.keys(err.fields || {}).length ? "Please correct the highlighted fields." : err.message);
    } finally { setBusy(false); }
  };

  return (
    <Modal title={editing ? "Edit tenant" : "Add tenant"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Full name" required value={f.full_name} onChange={set("full_name")} error={errors.full_name} />
          <TextField label="Phone" type="tel" required value={f.phone} onChange={set("phone")} error={errors.phone} />
        </div>
        <TextField label="Email (optional)" type="email" value={f.email} onChange={set("email")} error={errors.email}
          hint="Used to email the invite link. You can also share the link yourself." />
        <fieldset className="grid gap-4 rounded-md border border-line p-4 sm:grid-cols-2">
          <legend className="px-1 text-sm font-semibold">Emergency contact (optional)</legend>
          <TextField label="Name" value={f.emergency_contact_name} onChange={set("emergency_contact_name")} error={errors.emergency_contact_name} />
          <TextField label="Phone" type="tel" value={f.emergency_contact_phone} onChange={set("emergency_contact_phone")} error={errors.emergency_contact_phone} />
        </fieldset>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy}>{editing ? "Save changes" : "Add tenant"}</Button>
        </div>
      </form>
    </Modal>
  );
}
