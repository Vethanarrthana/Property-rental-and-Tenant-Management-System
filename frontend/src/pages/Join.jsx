import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { get, post } from "../api";
import { useAuth } from "../auth";
import { Button, Notice, Spinner, TextField } from "../components/ui";

export default function Join() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const { user, acceptSession, logout } = useAuth();
  const nav = useNavigate();
  const [invite, setInvite] = useState(null);
  const [invalid, setInvalid] = useState("");
  const [f, setF] = useState({ email: "", password: "" });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return setInvalid("This invite link is incomplete. Ask your owner for a new one.");
    get(`/api/invites/${encodeURIComponent(token)}`).then(setInvite).catch((e) => setInvalid(e.message));
  }, [token]);

  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(""); setErrors({});
    try { acceptSession(await post("/api/invites/accept", { token, ...f })); nav("/my-home"); }
    catch (err) { setErrors(err.fields || {}); setError(Object.keys(err.fields || {}).length ? "" : err.message); }
    finally { setBusy(false); }
  };
  const claim = async () => {
    setBusy(true); setError("");
    try { await post("/api/invites/claim", { token }); nav("/my-home"); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  };

  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <div className="w-full max-w-sm">
        <p className="mb-6 font-display text-xl font-bold text-pine">Rental Manager</p>
        {invalid && <><Notice>{invalid}</Notice><p className="mt-4 text-sm"><Link className="font-semibold text-pine" to="/login">Go to sign in</Link></p></>}
        {!invalid && !invite && <Spinner />}
        {invite && (
          <>
            <h1 className="text-3xl font-bold">Hello, {invite.tenant_name}</h1>
            <p className="mt-1 text-sm text-muted">{invite.owner_name} invited you to see your tenancy and agreement online.</p>
            <div className="mt-6">
              {user?.role === "tenant" && (
                <div className="space-y-3">
                  {error && <Notice>{error}</Notice>}
                  <p className="text-sm">You are signed in as {user.email}.</p>
                  <Button busy={busy} onClick={claim} className="w-full">Add this tenancy to my account</Button>
                </div>
              )}
              {user && user.role !== "tenant" && (
                <div className="space-y-3">
                  <Notice tone="info">You are signed in with an owner account. Sign out to accept this tenant invite.</Notice>
                  <Button variant="secondary" onClick={logout}>Sign out</Button>
                </div>
              )}
              {!user && (
                <form onSubmit={submit} className="space-y-4">
                  {error && <Notice>{error}</Notice>}
                  <TextField label="Email" type="email" required autoComplete="email" value={f.email} error={errors.email}
                    onChange={(e) => setF({ ...f, email: e.target.value })} />
                  <TextField label="Choose a password" type="password" required autoComplete="new-password" value={f.password} error={errors.password}
                    hint="At least 8 characters, with a letter and a number." onChange={(e) => setF({ ...f, password: e.target.value })} />
                  <Button busy={busy} className="w-full">Create my account</Button>
                  <p className="text-sm text-muted">Already have a tenant account? <Link className="font-semibold text-pine" to="/login">Sign in</Link>, then open this link again.</p>
                </form>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
