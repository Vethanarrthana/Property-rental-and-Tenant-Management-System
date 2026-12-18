import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { post } from "../api";
import { useAuth } from "../auth";
import { Button, Notice, TextField } from "../components/ui";
import { HouseArt } from "../art/illustrations";
import { CheckCircle2, ReceiptText } from "lucide-react";
import { homeFor } from "../format";

function Shell({ title, subtitle, children, footer }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <div className="hero-gradient relative hidden overflow-hidden p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="grain pointer-events-none absolute inset-0 opacity-70" />
        <div className="relative flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-white/15 backdrop-blur">
            <ReceiptText size={20} />
          </span>
          <p className="font-display text-xl font-bold">Rental Manager</p>
        </div>
        <div className="relative">
          <h2 className="font-display text-4xl font-bold leading-tight">Every rupee of rent,<br />every repair, in one place.</h2>
          <p className="mt-4 max-w-md text-white/80">Track properties, tenants, dues and maintenance without a notebook or a spreadsheet.</p>
          <HouseArt className="mt-8 w-full max-w-md drop-shadow-2xl" />
          <ul className="mt-8 grid max-w-md grid-cols-2 gap-3 text-sm text-white/90">
            {["Automatic monthly rent", "Receipts in seconds", "Overdue alerts", "Tenant portal"].map((t) => (
              <li key={t} className="flex items-center gap-2"><CheckCircle2 size={16} className="text-amber" />{t}</li>
            ))}
          </ul>
        </div>
        <p className="relative text-sm text-white/60">Built for owners with a handful of properties.</p>
      </div>
      <div className="flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2.5 lg:hidden">
            <span className="hero-gradient grid h-9 w-9 place-items-center rounded-xl text-white"><ReceiptText size={19} /></span>
            <p className="font-display text-lg font-bold">Rental Manager</p>
          </div>
          <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
          {subtitle && <p className="mt-1.5 text-sm text-muted">{subtitle}</p>}
          <div className="mt-7">{children}</div>
          {footer && <p className="mt-7 text-sm text-muted">{footer}</p>}
        </div>
      </div>
    </div>
  );
}

function useSubmit(fn) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fields, setFields] = useState({});
  const run = async (e) => {
    e.preventDefault();
    setBusy(true); setError(""); setFields({});
    try { await fn(); }
    catch (err) { setError(err.fields && Object.keys(err.fields).length ? "" : err.message); setFields(err.fields || {}); }
    finally { setBusy(false); }
  };
  return { busy, error, fields, run };
}

export function Login() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ email: "", password: "" });
  const { busy, error, fields, run } = useSubmit(async () => { const u = await login(f.email, f.password); nav(homeFor(u)); });
  if (user) return <Navigate to={homeFor(user)} replace />;
  return (
    <Shell title="Sign in" subtitle="Welcome back."
      footer={<>New here? <Link className="font-semibold text-pine" to="/register">Create an owner account</Link></>}>
      <form onSubmit={run} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <TextField label="Email" type="email" autoComplete="email" required value={f.email} error={fields.email}
          onChange={(e) => setF({ ...f, email: e.target.value })} />
        <TextField label="Password" type="password" autoComplete="current-password" required value={f.password} error={fields.password}
          onChange={(e) => setF({ ...f, password: e.target.value })} />
        <Button busy={busy} className="w-full">Sign in</Button>
        <p className="text-sm"><Link className="font-semibold text-pine" to="/forgot-password">Forgot your password?</Link></p>
      </form>
    </Shell>
  );
}

export function Register() {
  const { user, register } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ full_name: "", email: "", phone: "", password: "" });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const { busy, error, fields, run } = useSubmit(async () => { await register(f); nav("/properties"); });
  if (user) return <Navigate to={homeFor(user)} replace />;
  return (
    <Shell title="Create your account" subtitle="For property owners. Tenants join with an invite link from their owner."
      footer={<>Already registered? <Link className="font-semibold text-pine" to="/login">Sign in</Link></>}>
      <form onSubmit={run} className="space-y-4">
        {error && <Notice>{error}</Notice>}
        <TextField label="Full name" required value={f.full_name} onChange={set("full_name")} error={fields.full_name} autoComplete="name" />
        <TextField label="Email" type="email" required value={f.email} onChange={set("email")} error={fields.email} autoComplete="email" />
        <TextField label="Phone" type="tel" required value={f.phone} onChange={set("phone")} error={fields.phone} autoComplete="tel" />
        <TextField label="Password" type="password" required value={f.password} onChange={set("password")} error={fields.password}
          hint="At least 8 characters, with a letter and a number." autoComplete="new-password" />
        <Button busy={busy} className="w-full">Create account</Button>
      </form>
    </Shell>
  );
}

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [done, setDone] = useState("");
  const { busy, error, run } = useSubmit(async () => { setDone((await post("/api/auth/forgot-password", { email })).message); });
  return (
    <Shell title="Reset your password" subtitle="Enter your account email and we will send you a reset link."
      footer={<Link className="font-semibold text-pine" to="/login">Back to sign in</Link>}>
      {done ? <Notice tone="success">{done}</Notice> : (
        <form onSubmit={run} className="space-y-4">
          {error && <Notice>{error}</Notice>}
          <TextField label="Email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <Button busy={busy} className="w-full">Send reset link</Button>
        </form>
      )}
    </Shell>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(false);
  const { busy, error, fields, run } = useSubmit(async () => {
    await post("/api/auth/reset-password", { token: params.get("token") || "", password });
    setDone(true);
  });
  return (
    <Shell title="Choose a new password" footer={<Link className="font-semibold text-pine" to="/login">Back to sign in</Link>}>
      {done ? <Notice tone="success">Password updated. You can sign in now.</Notice> : (
        <form onSubmit={run} className="space-y-4">
          {error && <Notice>{error}</Notice>}
          <TextField label="New password" type="password" required value={password} error={fields.password}
            hint="At least 8 characters, with a letter and a number." autoComplete="new-password"
            onChange={(e) => setPassword(e.target.value)} />
          <Button busy={busy} className="w-full">Save new password</Button>
        </form>
      )}
    </Shell>
  );
}
