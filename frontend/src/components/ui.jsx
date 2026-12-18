import { useEffect, useId, useRef } from "react";
import { STATUS_LABELS } from "../format";
import { EmptyArt } from "../art/illustrations";

const BTN = {
  primary: "bg-pine text-white shadow-[0_6px_16px_-8px_rgb(31_94_75/0.7)] hover:bg-pine-dark hover:-translate-y-px disabled:opacity-50 disabled:shadow-none",
  secondary: "border border-line bg-white text-ink shadow-sm hover:border-pine/40 hover:bg-pine-soft/50 disabled:opacity-50",
  danger: "border border-danger/60 bg-white text-danger hover:bg-danger-soft disabled:opacity-50",
  ghost: "text-pine hover:bg-pine-soft disabled:opacity-50",
};

export function Button({ variant = "primary", busy, children, className = "", ...rest }) {
  return (
    <button
      {...rest}
      disabled={busy || rest.disabled}
      className={`inline-flex min-h-10 items-center justify-center gap-2 rounded-xl px-4 text-sm font-semibold transition-all duration-150 ${BTN[variant]} ${className}`}
    >
      {busy ? "Please wait…" : children}
    </button>
  );
}

export function Field({ label, error, hint, children }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">{label}</label>
      {children(id, !!error)}
      {hint && !error && <p className="mt-1 text-xs text-muted">{hint}</p>}
      {error && <p className="mt-1 text-xs text-danger" role="alert">{Array.isArray(error) ? error[0] : error}</p>}
    </div>
  );
}

const inputCls = (bad) =>
  `w-full rounded-xl border bg-white px-3.5 py-2.5 text-sm shadow-sm transition focus:border-pine focus:ring-4 focus:ring-pine/10 ${bad ? "border-danger" : "border-line"} placeholder:text-muted/70`;

export const TextField = ({ label, error, hint, ...props }) => (
  <Field label={label} error={error} hint={hint}>
    {(id, bad) => <input id={id} {...props} className={inputCls(bad)} aria-invalid={bad} />}
  </Field>
);

export const SelectField = ({ label, error, children, ...props }) => (
  <Field label={label} error={error}>
    {(id, bad) => <select id={id} {...props} className={inputCls(bad)}>{children}</select>}
  </Field>
);

export const TextAreaField = ({ label, error, ...props }) => (
  <Field label={label} error={error}>
    {(id, bad) => <textarea id={id} rows={3} {...props} className={inputCls(bad)} />}
  </Field>
);

export function Notice({ tone = "error", children }) {
  const tones = {
    error: "bg-danger-soft text-danger",
    success: "bg-pine-soft text-pine-dark",
    info: "bg-slate-soft text-ink",
  };
  return <p role={tone === "error" ? "alert" : "status"} className={`rounded-md px-3 py-2 text-sm ${tones[tone]}`}>{children}</p>;
}

export function Modal({ title, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    ref.current?.focus();
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/40 p-4 sm:items-center" onMouseDown={onClose}>
      <div
        ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
        onMouseDown={(e) => e.stopPropagation()}
        className="my-8 w-full max-w-xl rounded-lg bg-white p-5 sm:p-6"
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-xl font-bold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded p-1 text-xl leading-none text-muted hover:bg-slate-soft">×</button>
        </div>
        {children}
      </div>
    </div>
  );
}

const STATUS_STYLE = {
  available: "bg-pine-soft text-pine-dark ring-1 ring-pine/15",
  occupied: "bg-ink text-white",
  maintenance: "bg-amber-soft text-amber ring-1 ring-amber/20",
};
export const StatusBadge = ({ status }) => (
  <span className={`inline-block rounded px-2 py-0.5 text-xs font-semibold ${STATUS_STYLE[status]}`}>{STATUS_LABELS[status]}</span>
);

/** One small block per unit: filled = occupied, outlined = available, hatched = maintenance. */
export function UnitStrip({ units, total, occupied }) {
  if (!total) return <p className="text-sm text-muted">No units yet</p>;
  const shown = Math.min(total, 24);
  return (
    <div aria-label={`${occupied} of ${total} units occupied`} className="flex flex-wrap gap-1">
      {Array.from({ length: shown }, (_, i) => {
        const status = units ? units[i]?.status : i < occupied ? "occupied" : "available";
        const cls =
          status === "occupied" ? "bg-ink border-ink"
          : status === "maintenance" ? "border-amber bg-amber-soft"
          : "border-pine bg-white";
        return <span key={i} className={`h-4 w-4 rounded-sm border ${cls}`} />;
      })}
      {total > shown && <span className="ml-1 text-xs text-muted">+{total - shown}</span>}
    </div>
  );
}

export const Spinner = ({ label = "Loading…" }) => <p className="py-10 text-center text-sm text-muted" role="status">{label}</p>;

export function EmptyState({ title, body, action, art = "properties" }) {
  return (
    <div className="surface flex flex-col items-center px-6 py-10 text-center">
      <EmptyArt kind={art} className="h-40 w-auto" />
      <h3 className="mt-4 text-lg font-bold">{title}</h3>
      {body && <p className="mx-auto mt-1 max-w-md text-sm text-muted">{body}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

/** Page title row with an optional eyebrow and actions. */
export function PageHeader({ eyebrow, title, actions, children }) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
      <div>
        {eyebrow && <p className="eyebrow mb-1">{eyebrow}</p>}
        <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
        {children && <div className="mt-1 text-sm text-muted">{children}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export const Card = ({ className = "", children, ...rest }) => (
  <div {...rest} className={`surface p-5 ${className}`}>{children}</div>
);
