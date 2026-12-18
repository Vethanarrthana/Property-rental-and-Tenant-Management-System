export function ChargeStatus({ c }) {
  if (c.is_void) return <span className="rounded bg-slate-soft px-2 py-0.5 text-xs font-semibold text-muted">Void</span>;
  const map = {
    paid: ["bg-pine-soft text-pine-dark", "Paid"],
    partial: ["bg-amber-soft text-amber", "Part paid"],
    unpaid: ["bg-slate-soft text-ink", "Unpaid"],
  };
  const [cls, label] = map[c.status];
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={`rounded px-2 py-0.5 text-xs font-semibold ${cls}`}>{label}</span>
      {c.is_overdue && <span className="rounded bg-danger-soft px-2 py-0.5 text-xs font-semibold text-danger">{c.days_overdue}d overdue</span>}
    </span>
  );
}
