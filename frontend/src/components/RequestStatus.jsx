import { PRIORITY_LABELS, REQUEST_STATUS } from "../format";

const STYLE = {
  open: "bg-amber-soft text-amber",
  reopened: "bg-danger-soft text-danger",
  assigned: "bg-slate-soft text-ink",
  in_progress: "bg-slate-soft text-ink",
  resolved: "bg-pine-soft text-pine-dark",
  closed: "bg-pine text-white",
};
export function RequestStatus({ status }) {
  return <span className={`inline-block rounded px-2 py-0.5 text-xs font-semibold ${STYLE[status]}`}>{REQUEST_STATUS[status]}</span>;
}

export function PriorityTag({ priority }) {
  const cls = priority === "high" ? "text-danger font-semibold" : "text-muted";
  return <span className={`text-xs ${cls}`}>{PRIORITY_LABELS[priority]} priority</span>;
}
