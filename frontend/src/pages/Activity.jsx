import { useEffect, useState } from "react";
import { get } from "../api";
import { EmptyState, Notice, Spinner } from "../components/ui";
import { ACTION_LABELS } from "../format";

/** The record of changes made from your account. Nothing here can be edited. */
export default function Activity() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { get("/api/activity?per_page=100").then(setData).catch((e) => setError(e.message)); }, []);
  if (error) return <Notice>{error}</Notice>;
  if (!data) return <Spinner />;
  return (
    <div>
      <h1 className="mb-2 text-3xl font-bold">Activity</h1>
      <p className="mb-6 text-sm text-muted">Every payment, change and decision made from your account. Records cannot be edited or deleted.</p>
      {data.items.length === 0 && <EmptyState art="documents" title="Nothing yet" body="Changes you make will be listed here." />}
      {data.items.length > 0 && (
        <ol className="surface divide-y divide-line overflow-hidden">
          {data.items.map((a) => (
            <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-2 px-4 py-3 text-sm">
              <div>
                <p className="font-semibold">{ACTION_LABELS[a.action] || a.action}</p>
                <p className="text-muted">{detailText(a)}</p>
              </div>
              <time className="num text-xs text-muted">{new Date(a.created_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</time>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function detailText(a) {
  const d = a.detail || {};
  const parts = [];
  if (d.amount) parts.push(`₹${Number(d.amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`);
  if (d.receipt) parts.push(`receipt ${d.receipt}`);
  if (d.reason) parts.push(`reason: ${d.reason}`);
  if (d.to) parts.push(`to ${String(d.to).replace("_", " ")}`);
  if (d.fields) parts.push(`changed ${d.fields.join(", ")}`);
  return parts.length ? parts.join(" · ") : `${a.entity} #${a.entity_id ?? ""}`.trim();
}
