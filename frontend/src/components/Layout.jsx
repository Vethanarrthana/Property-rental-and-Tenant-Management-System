import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Activity, BarChart3, Building2, FileText, Home, LayoutDashboard, LogOut, Menu, Users, Wallet, Wrench, X, ReceiptText,
} from "lucide-react";
import { useAuth } from "../auth";
import { Avatar } from "../art/illustrations";
import NotificationBell from "./NotificationBell";

const OWNER_NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/properties", label: "Properties", icon: Building2 },
  { to: "/tenants", label: "Tenants", icon: Users },
  { to: "/agreements", label: "Agreements", icon: FileText },
  { to: "/rent", label: "Rent", icon: Wallet },
  { to: "/maintenance", label: "Maintenance", icon: Wrench },
  { to: "/reports", label: "Reports", icon: BarChart3 },
  { to: "/activity", label: "Activity", icon: Activity },
];
const TENANT_NAV = [
  { to: "/my-home", label: "My home", icon: Home },
  { to: "/my-repairs", label: "Repairs", icon: Wrench },
];

function NavItems({ items, onNavigate }) {
  return items.map(({ to, label, icon: Icon }) => (
    <NavLink key={to} to={to} onClick={onNavigate} className="nav-link">
      <Icon size={18} strokeWidth={2.1} aria-hidden="true" />
      <span>{label}</span>
    </NavLink>
  ));
}

export default function Layout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const items = user.role === "tenant" ? TENANT_NAV : OWNER_NAV;
  const close = () => setOpen(false);

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 px-2 pt-1">
        <span className="hero-gradient grid h-9 w-9 place-items-center rounded-xl text-white shadow-md">
          <ReceiptText size={19} strokeWidth={2.2} />
        </span>
        <div>
          <p className="font-display text-[1.05rem] font-bold leading-none">Rental Manager</p>
          <p className="mt-1 text-[11px] text-muted">{user.role === "tenant" ? "Tenant portal" : "Owner workspace"}</p>
        </div>
      </div>
      <nav className="mt-7 flex flex-col gap-1" aria-label="Main">
        <NavItems items={items} onNavigate={close} />
      </nav>
      <div className="mt-auto space-y-3 border-t border-line pt-4">
        <NavLink to="/profile" onClick={close} className="nav-link">
          <Avatar name={user.full_name} size={30} />
          <span className="min-w-0 flex-1 truncate">{user.full_name}</span>
        </NavLink>
        <button onClick={logout} className="nav-link w-full text-left text-danger hover:bg-danger-soft hover:text-danger">
          <LogOut size={18} aria-hidden="true" /> Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen">
      {/* desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-line bg-white/90 p-4 backdrop-blur md:block">
        {sidebar}
      </aside>

      {/* mobile top bar */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-line bg-white/90 px-4 py-3 backdrop-blur md:hidden">
        <button onClick={() => setOpen(true)} aria-label="Open menu" className="rounded-lg p-2 hover:bg-slate-soft">
          <Menu size={22} />
        </button>
        <p className="font-display font-bold text-pine">Rental Manager</p>
        <NotificationBell compact />
      </header>
      {open && (
        <div className="fixed inset-0 z-40 md:hidden" role="dialog" aria-modal="true">
          <div className="absolute inset-0 bg-ink/40" onClick={close} />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] bg-white p-4 shadow-2xl">
            <button onClick={close} aria-label="Close menu" className="mb-2 rounded-lg p-2 hover:bg-slate-soft"><X size={20} /></button>
            {sidebar}
          </aside>
        </div>
      )}

      <div className="min-w-0 md:pl-64">
        {/* desktop top bar */}
        <div className="sticky top-0 z-20 hidden items-center justify-end gap-3 border-b border-line bg-paper/80 px-8 py-3 backdrop-blur md:flex">
          <NotificationBell />
        </div>
        <main key={location.pathname} className="mx-auto w-full min-w-0 max-w-6xl p-4 sm:p-6 lg:p-8 animate-[fade_.35s_ease]">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
