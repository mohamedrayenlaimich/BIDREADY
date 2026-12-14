import { useQuery } from "@tanstack/react-query";
import { isAxiosError } from "axios";
import {
  CalendarDays,
  CircleAlert,
  Clock3,
  FileCheck2,
  Plus,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import { fetchHealth, getApiErrorMessage } from "../../../lib/api-client";
import { useAuth } from "../../auth/services/AuthProvider";
import { getCurrentOrganization } from "../../organizations/services/organizations";
import { listAllTenders } from "../../tenders/services/tenders";

const todayLabel = new Intl.DateTimeFormat("en-US", {
  weekday: "long",
  month: "long",
  day: "numeric",
  year: "numeric",
}).format(new Date()).toUpperCase();

export function DashboardPage() {
  const { session } = useAuth();
  const health = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });
  const organization = useQuery({
    queryKey: ["organization", "current"],
    queryFn: getCurrentOrganization,
    retry: false,
  });
  const tenders = useQuery({
    queryKey: ["tenders", "dashboard"],
    queryFn: listAllTenders,
    enabled: organization.isSuccess,
    retry: false,
  });
  const organizationMissing = organization.isError
    && isAxiosError(organization.error)
    && organization.error.response?.status === 404;

  return (
    <section className="page-wrap">
      <header className="topbar">
        <div className="breadcrumbs">Workspace <span>/</span> Overview</div>
        <div className="topbar-actions">
          <span className={`connection-status${health.isSuccess ? " online" : ""}`}>
            <span className="status-dot" />
            {health.isPending ? "Connecting" : health.isSuccess ? "All systems normal" : "API unavailable"}
          </span>
          <button className="icon-button" aria-label="Notifications">
            <CircleAlert size={18} />
          </button>
          <span className="topbar-avatar">
            {(session?.user.email?.slice(0, 1) ?? "U").toUpperCase()}
          </span>
        </div>
      </header>

      <div className="page-heading dashboard-heading">
        <div>
          <p className="eyebrow">{todayLabel}</p>
          <h1>Your procurement workspace</h1>
          <p className="page-description">
            Organize tenders, documents, and submission readiness in one place.
          </p>
        </div>
        <Link className="primary-button" to="/tenders">
          <Plus size={17} /> Add a tender
        </Link>
      </div>

      <div className="metric-grid">
        <article className="metric-card">
          <div className="metric-top">
            <span className="metric-label">Active tenders</span>
            <span className="metric-icon purple"><Clock3 size={18} /></span>
          </div>
          <div className="metric-value">
            {tenders.isSuccess
              ? tenders.data.filter((tender) => ["active", "under_review", "in_progress", "ready"].includes(tender.status)).length
              : "—"}
          </div>
          <div className="metric-foot">
            {tenders.isError ? getApiErrorMessage(tenders.error, "Tender data unavailable.") : "From your organization’s current tender list"}
          </div>
        </article>
        <article className="metric-card">
          <div className="metric-top">
            <span className="metric-label">Requirements to review</span>
            <span className="metric-icon orange"><FileCheck2 size={18} /></span>
          </div>
          <div className="metric-value">—</div>
          <div className="metric-foot">Requirement review is not available yet</div>
        </article>
        <article className="metric-card">
          <div className="metric-top">
            <span className="metric-label">Compliance rate</span>
            <span className="metric-icon green"><FileCheck2 size={18} /></span>
          </div>
          <div className="metric-value">—</div>
          <div className="metric-foot">Shown when compliance review is available</div>
        </article>
        <article className="metric-card">
          <div className="metric-top">
            <span className="metric-label">Upcoming deadlines</span>
            <span className="metric-icon blue"><CalendarDays size={18} /></span>
          </div>
          <div className="metric-value">—</div>
          <div className="metric-foot">
            {tenders.isSuccess
              ? `${tenders.data.filter((tender) => tender.submission_deadline && new Date(tender.submission_deadline) >= new Date() && new Date(tender.submission_deadline) <= new Date(Date.now() + 30 * 24 * 60 * 60 * 1000)).length} deadlines in the next 30 days`
              : "Based on tender deadlines in the next 30 days"}
          </div>
        </article>
      </div>

      <div className="content-grid">
        <section className="panel priority-panel">
          <div className="panel-heading">
            <div>
              <h2>Getting started</h2>
              <p>Set up the essentials for your bid workspace.</p>
            </div>
          </div>
          <div className="action-list">
            <article className="action-row">
              <span className="action-icon blue"><span className="step-number">1</span></span>
              <div className="action-copy">
                <strong>{organization.isSuccess ? organization.data.name : "Connect your organization"}</strong>
                <span>
                  {organization.isSuccess
                    ? "Your organization workspace is connected."
                    : organization.isPending
                      ? "Checking organization access…"
                      : organizationMissing
                        ? "Organization setup is not complete."
                        : getApiErrorMessage(organization.error, "Organization details are unavailable.")}
                </span>
              </div>
              {organization.isSuccess ? (
                <span className="due-label green">Connected</span>
              ) : organizationMissing ? (
                <Link className="due-label blue" to="/onboarding">Set up</Link>
              ) : (
                <span className="due-label blue">
                  {organization.isPending ? "Checking" : "Unavailable"}
                </span>
              )}
            </article>
            <article className="action-row">
              <span className="action-icon amber"><span className="step-number">2</span></span>
              <div className="action-copy">
                <strong>Add your first tender</strong>
                <span>Create a workspace for an opportunity.</span>
              </div>
              <Link className="due-label amber" to="/tenders">Open tenders</Link>
            </article>
            <article className="action-row">
              <span className="action-icon green"><span className="step-number">3</span></span>
              <div className="action-copy">
                <strong>Review requirements and evidence</strong>
                <span>Store reusable company evidence and tender files in the private library.</span>
              </div>
              <Link className="due-label green" to="/documents">Open library</Link>
            </article>
          </div>
        </section>

        <section className="panel assistant-panel">
          <div className="assistant-heading">
            <span className="assistant-icon"><Sparkles size={18} /></span>
            <span className="assistant-tag">BIDREADY INTELLIGENCE</span>
          </div>
          <h2>Your bid desk, at a glance.</h2>
          <p>
            Tender opportunities and private company evidence are ready to organize here.
          </p>
          <div className="assistant-divider" />
          <div className="assistant-note">
            <span className="note-dot" />
            <span>Requirement analysis and AI recommendations are not available yet. Recommendations must be reviewable and source-linked.</span>
          </div>
        </section>
      </div>
      <footer className="dashboard-footer">
        <span>BidReady workspace</span>
        <span>Secure by design <span className="footer-separator">·</span> Built for confident bids</span>
      </footer>
    </section>
  );
}
