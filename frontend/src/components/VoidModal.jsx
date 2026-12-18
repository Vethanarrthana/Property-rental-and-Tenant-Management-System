import { useState } from "react";
import { post } from "../api";
import { Button, Modal, Notice, TextField } from "./ui";

/** Voiding keeps the record and asks for a reason. Used for charges and payments. */
export default function VoidModal({ title, body, url, onClose, onDone }) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError("");
    try { await post(url, { reason }); onDone(); }
    catch (err) { setError(err.fields?.reason?.[0] || err.message); }
    finally { setBusy(false); }
  };
  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <p className="text-sm">{body}</p>
        <TextField label="Reason" required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)}
          placeholder="For example: entered by mistake, cheque bounced, waived" />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Keep it</Button>
          <Button variant="danger" busy={busy}>Void</Button>
        </div>
      </form>
    </Modal>
  );
}
