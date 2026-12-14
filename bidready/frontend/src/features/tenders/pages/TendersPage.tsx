import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { getApiErrorMessage } from "../../../lib/api-client";
import { deleteTender, listTenders, type TenderStatus } from "../services/tenders";

const statusLabels: Record<TenderStatus, string> = {
  draft: "Draft",
  under_review: "Under review",
  in_progress: "In progress",
  ready: "Ready",
  submitted: "Submitted",
  archived: "Archived",
  active: "Active",
  awarded: "Awarded",
  lost: "Lost",
};

const statusOptions: TenderStatus[] = [
  "draft",
  "under_review",
  "in_progress",
  "ready",
  "submitted",
  "archived",
  "active",
  "awarded",
  "lost",
];

export function TendersPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<TenderStatus | "">("");
  const [error, setError] = useState("");
  const tenders = useQuery({
    queryKey: ["tenders", search, status],
    queryFn: () => listTenders({ q: search, status }),
  });
  const removeTender = useMutation({
    mutationFn: deleteTender,
    onSuccess: async () => {
      setError("");
      await queryClient.invalidateQueries({ queryKey: ["tenders"] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not delete the tender.")),
  });

  function confirmDelete(tenderId: string, title: string) {
    if (window.confirm(`Delete "${title}" and its tender documents? This cannot be undone.`)) {
      removeTender.mutate(tenderId);
    }
  }

  return (
    <section className="page-wrap">
      <header className="page-heading">
        <div>
          <p className="eyebrow">OPPORTUNITY PIPELINE</p>
          <h1>Tenders</h1>
          <p className="page-description">Track opportunities and submission readiness for your organization.</p>
        </div>
        <Link className="primary-button" to="/tenders/new">Create tender</Link>
      </header>

      <div className="list-toolbar">
        <label>
          <span className="sr-only">Search tenders</span>
          <input
            type="search"
            aria-label="Search tenders"
            placeholder="Search title, reference, authority…"
            value={search}
            onChange={(event) => setSearch(event.currentTarget.value)}
          />
        </label>
        <label>
          <span className="sr-only">Filter by status</span>
          <select
            aria-label="Filter by status"
            value={status}
            onChange={(event) => setStatus(event.currentTarget.value as TenderStatus | "")}
          >
            <option value="">All statuses</option>
            {statusOptions.map((option) => (
              <option key={option} value={option}>{statusLabels[option]}</option>
            ))}
          </select>
        </label>
      </div>

      {error && <div className="form-message error" role="alert">{error}</div>}
      {tenders.isPending && <div className="empty-panel" role="status">Loading tenders…</div>}
      {tenders.isError && (
        <div className="form-message error" role="alert">
          {getApiErrorMessage(tenders.error, "Could not load tenders. Try again.")}
        </div>
      )}
      {tenders.isSuccess && tenders.data.length === 0 && (
        <div className="empty-panel">
          <span className="empty-icon">↗</span>
          <h2>No tenders found</h2>
          <p>{search || status ? "Adjust your search or filters." : "Create a tender to start tracking a real opportunity."}</p>
          {!search && !status && <Link className="primary-button" to="/tenders/new">Create tender</Link>}
        </div>
      )}
      {tenders.isSuccess && tenders.data.length > 0 && (
        <div className="table-scroll panel">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Tender</th>
                <th scope="col">Authority</th>
                <th scope="col">Deadline</th>
                <th scope="col">Status</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {tenders.data.map((tender) => (
                <tr key={tender.id}>
                  <td>
                    <Link className="table-title" to={`/tenders/${tender.id}`}>{tender.title}</Link>
                    <span className="table-subtitle">{tender.reference_number || "No reference number"}</span>
                  </td>
                  <td>{tender.issuing_authority || "—"}</td>
                  <td>{tender.submission_deadline ? new Date(tender.submission_deadline).toLocaleString() : "Not set"}</td>
                  <td><span className="status-badge">{statusLabels[tender.status]}</span></td>
                  <td>
                    <button
                      className="text-button danger-text"
                      type="button"
                      disabled={removeTender.isPending}
                      onClick={() => confirmDelete(tender.id, tender.title)}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
