import { NavLink, Outlet } from "react-router-dom";
import type { MeResponse } from "../api/types";

interface LayoutProps {
  user: MeResponse;
  onSignOut: () => void;
}

export function Layout({ user, onSignOut }: LayoutProps) {
  const isManagerOrAdmin =
    user.access_role === "manager" || user.access_role === "admin";
  const isAdmin = user.access_role === "admin";

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Portal navigation">
        <div className="sidebar-brand">OpenClaw</div>
        <div className="sidebar-user">
          <div className="sidebar-user-name">{user.display_name}</div>
          <div className="sidebar-user-role">{user.access_role}</div>
        </div>
        <nav className="sidebar-nav">
          <NavLink to="/" end>
            My Reports
          </NavLink>
          <NavLink to="/account">My Account</NavLink>
          {isManagerOrAdmin && <NavLink to="/team">Team Summary</NavLink>}
          {isManagerOrAdmin && (
            <NavLink to="/admin/employees">Employees</NavLink>
          )}
          {isManagerOrAdmin && (
            <NavLink to="/admin/computers">Computers</NavLink>
          )}
          {isManagerOrAdmin && (
            <NavLink to="/admin/ingest-health">Ingest Health</NavLink>
          )}
          {isAdmin && <NavLink to="/admin/staff">Staff</NavLink>}
          {isAdmin && <NavLink to="/admin/policy">Org Policy</NavLink>}
          {isAdmin && <NavLink to="/admin/audit">Audit Log</NavLink>}
        </nav>
        <button type="button" className="btn-secondary" onClick={onSignOut}>
          Sign out
        </button>
      </aside>
      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
}
