import { useState } from "react";
import { patch, post, tokens } from "../api";
import { useAuth } from "../auth";
import { Button, Notice, TextField } from "../components/ui";

export default function Profile() {
  const { user, setUser } = useAuth();
  const [f, setF] = useState({ full_name: user.full_name, phone: user.phone || "" });
  const [fe, setFe] = useState({});
  const [saved, setSaved] = useState(false);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [pe, setPe] = useState({});
  const [pwMsg, setPwMsg] = useState("");
  const [err, setErr] = useState("");

  const saveProfile = async (e) => {
    e.preventDefault(); setFe({}); setSaved(false); setErr("");
    try { setUser((await patch("/api/auth/me", f)).user); setSaved(true); }
    catch (x) { setFe(x.fields || {}); if (!Object.keys(x.fields || {}).length) setErr(x.message); }
  };
  const changePw = async (e) => {
    e.preventDefault(); setPe({}); setPwMsg(""); setErr("");
    try {
      const d = await post("/api/auth/change-password", pw);
      tokens.set(d); // other devices are signed out; this one continues
      setPw({ current_password: "", new_password: "" });
      setPwMsg("Password changed. Other devices have been signed out.");
    } catch (x) { setPe(x.fields || {}); if (!Object.keys(x.fields || {}).length) setErr(x.message); }
  };

  return (
    <div className="max-w-xl">
      <h1 className="mb-6 text-3xl font-bold">My account</h1>
      {err && <div className="mb-4"><Notice>{err}</Notice></div>}
      <form onSubmit={saveProfile} className="mb-8 space-y-4 rounded-lg border border-line bg-white p-5">
        <h2 className="text-xl font-bold">Profile</h2>
        <TextField label="Email" value={user.email} disabled readOnly hint="Your email is your sign-in and cannot be changed here." />
        <TextField label="Full name" value={f.full_name} error={fe.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
        <TextField label="Phone" value={f.phone} error={fe.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />
        {saved && <Notice tone="success">Profile saved.</Notice>}
        <Button>Save changes</Button>
      </form>
      <form onSubmit={changePw} className="space-y-4 rounded-lg border border-line bg-white p-5">
        <h2 className="text-xl font-bold">Change password</h2>
        <TextField label="Current password" type="password" autoComplete="current-password" required value={pw.current_password}
          error={pe.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
        <TextField label="New password" type="password" autoComplete="new-password" required value={pw.new_password}
          error={pe.new_password} hint="At least 8 characters, with a letter and a number."
          onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
        {pwMsg && <Notice tone="success">{pwMsg}</Notice>}
        <Button>Change password</Button>
      </form>
    </div>
  );
}
