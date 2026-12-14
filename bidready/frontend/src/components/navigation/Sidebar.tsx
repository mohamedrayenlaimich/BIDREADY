import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  BriefcaseBusiness,
  FileBarChart,
  FileStack,
  LayoutDashboard,
  Settings,
} from "lucide-react";
import { Link, NavLink } from "react-router-dom";
import { useAuth } from "../../features/auth/services/AuthProvider";
import { getCurrentOrganization } from "../../features/organizations/services/organizations";

const navigation = [
  { label: "Overview", to: "/", icon: LayoutDashboard, end: true },
  { label: "Tenders", to: "/tenders", icon: BriefcaseBusiness },
  { label: "Documents", to: "/documents", icon: FileStack },
  { label: "Reports", to: "/reports", icon: FileBarChart },
];

export function Sidebar() {
  const { session, signOut } = useAuth();
  const [signOutError, setSignOutError] = useState("");
  const organization = useQuery({
    queryKey: ["organization", "current"],
    queryFn: getCurrentOrganization,
    retry: false,
  });
  const email = session?.user.email ?? "Signed-in user";
  const initials = email.slice(0, 1).toUpperCase();
  const organizationName = organization.data?.name
    ?? (organization.isPending ? "Loading organization…" : "Organization setup");
  const organizationDetail = organization.data
    ? `${organization.data.role} · ${organization.data.members.length} member(s)`
    : organization.isError
      ? "No organization connected"
      : "Your workspace";

  return (
    <aside className="sidebar">
      <Link className="brand" to="/" aria-label="BidReady home">
        <span className="brand-mark">B</span>
        <span>bidready</span>
      </Link>
      <div className="workspace-switcher">
        <span className="workspace-avatar">+</span>
        <span className="workspace-copy">
          <strong>{organizationName}</strong>
          <small>{organizationDetail}</small>
        </span>
        {organization.isError && (
          <Link className="switcher-chevron" to="/onboarding" aria-label="Set up organization">
            +
          </Link>
        )}
      </div>
      <p className="nav-heading">WORKSPACE</p>
      <nav className="nav-list" aria-label="Main navigation">
        {navigation.map(({ label, to, icon: Icon, end }) => (
          <NavLink
            key={to}
            className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
            to={to}
            end={end}
          >
            <Icon size={18} strokeWidth={1.8} aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <NavLink className="nav-link" to="/settings">
          <Settings size={18} strokeWidth={1.8} aria-hidden="true" />
          <span>Settings</span>
        </NavLink>
        <button
          className="nav-link sidebar-logout"
          type="button"
          onClick={async () => {
            setSignOutError("");
            try {
              await signOut();
            } catch (error) {
              setSignOutError(error instanceof Error ? error.message : "Could not sign out.");
            }
          }}
        >
          <span aria-hidden="true">↪</span>
          <span>Sign out</span>
        </button>
        {signOutError && <p className="sidebar-error" role="alert">{signOutError}</p>}
        <div className="profile-card">
          <span className="profile-avatar">{initials}</span>
          <span className="workspace-copy">
            <strong>{email}</strong>
            <small>Authenticated account</small>
          </span>
        </div>
      </div>
    </aside>
  );
}
