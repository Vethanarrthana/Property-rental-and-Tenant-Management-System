import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Bell } from "lucide-react";
import { get, post } from "../api";
import { fmtDate } from "../format";

/** In-app notifications. Checks once a minute and when opened. */
export default function NotificationBell({ compact = false }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState({ items: [], unread_count: 0 });
  const ref = useRef(null);

  const load = () => get("/api/notifications?limit=20").then(setData).catch(() => {});
  useEffect(() => {
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const toggle = () => { setOpen(!open); if (!open) load(); };
  const markAll = async () => { await post("/api/notifications/read-all"); load(); };
  const markOne = async (n) => { if (!n.is_read) { await post(`/api/notifications/${n.id}/read`); load(); } };

  return (
    <div className="relative" ref={ref}>
      <button onClick={toggle} aria-label={`Notifications, ${data.unread_count} unread`}
        className="relative inline-flex items-center rounded-xl border border-line bg-white px-3 py-2 text-sm font-semibold shadow-sm hover:border-pine/40">
        <Bell size={17} className="mr-1.5" aria-hidden="true" />{compact ? "" : "Alerts"}
        {data.unread_count > 0 && (
          <span className="ml-2 inline-flex min-w-5 items-center justify-center rounded-full bg-amber px-1.5 text-xs text-white">{data.unread_count}</span>
        )}
      </button>
      {open && (
        <div className={`absolute ${compact ? "right-0" : "right-0"} top-full z-40 mt-2 w-80 max-w-[90vw] rounded-2xl border border-line bg-white shadow-2xl`}>
          <div className="flex items-center justify-between border-b border-line px-4 py-2">
            <p className="font-semibold">Notifications</p>
            {data.unread_count > 0 && <button onClick={markAll} className="text-xs font-semibold text-pine hover:underline">Mark all read</button>}
          </div>
          {data.items.length === 0 ? <p className="px-4 py-6 text-sm text-muted">Nothing yet.</p> : (
            <ul className="max-h-96 divide-y divide-line overflow-y-auto">
              {data.items.map((n) => (
                <li key={n.id} className={n.is_read ? "" : "bg-pine-soft/40"}>
                  <Link to={n.link || "#"} onClick={() => { markOne(n); setOpen(false); }} className="block px-4 py-3 text-sm hover:bg-slate-soft/60">
                    <p className={n.is_read ? "text-ink" : "font-semibold"}>{n.message}</p>
                    <p className="mt-0.5 text-xs text-muted">{fmtDate(n.created_at.slice(0, 10))}</p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
