import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { getApiErrorMessage } from "../../../lib/api-client";
import {
  deleteDocument,
  downloadDocument,
  listDocuments,
  type DocumentScope,
} from "../services/documents";
import { DocumentUploadForm } from "../components/DocumentUploadForm";

export function DocumentsPage() {
  const queryClient = useQueryClient();
  const [scope, setScope] = useState<DocumentScope | "">("");
  const [error, setError] = useState("");
  const documents = useQuery({
    queryKey: ["documents", scope],
    queryFn: () => listDocuments(scope || undefined),
  });
  const remove = useMutation({
    mutationFn: deleteDocument,
    onSuccess: async () => {
      setError("");
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not delete the document.")),
  });

  async function download(id: string, name: string) {
    setError("");
    try {
      const blob = await downloadDocument(id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = name;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (cause) {
      setError(getApiErrorMessage(cause, "Could not download the document."));
    }
  }

  function confirmDelete(id: string, name: string) {
    if (window.confirm(`Permanently delete "${name}"?`)) remove.mutate(id);
  }

  return (
    <section className="page-wrap">
      <header className="page-heading">
        <div>
          <p className="eyebrow">PRIVATE COMPANY EVIDENCE</p>
          <h1>Document library</h1>
          <p className="page-description">Manage reusable company evidence and tender files. Documents are private to your organization.</p>
        </div>
      </header>

      <DocumentUploadForm />

      <div className="list-toolbar">
        <h2 className="section-title">Uploaded documents</h2>
        <label>
          <span className="sr-only">Filter documents by type</span>
          <select
            aria-label="Filter documents by type"
            value={scope}
            onChange={(event) => setScope(event.currentTarget.value as DocumentScope | "")}
          >
            <option value="">All documents</option>
            <option value="company">Company evidence</option>
            <option value="tender">Tender documents</option>
          </select>
        </label>
      </div>
      {error && <div className="form-message error" role="alert">{error}</div>}
      {documents.isPending && <div className="empty-panel" role="status">Loading documents…</div>}
      {documents.isError && (
        <div className="form-message error" role="alert">
          {getApiErrorMessage(documents.error, "Could not load documents. Try again.")}
        </div>
      )}
      {documents.isSuccess && documents.data.length === 0 && (
        <div className="empty-panel">
          <span className="empty-icon">▤</span>
          <h2>No documents uploaded</h2>
          <p>Upload a company certificate or a file attached to one of your tenders.</p>
        </div>
      )}
      {documents.isSuccess && documents.data.length > 0 && (
        <div className="document-grid">
          {documents.data.map((item) => (
            <article className="panel document-card" key={item.id}>
              <div className="document-card-top">
                <span className="document-type-icon">▤</span>
                <span className={`status-badge${item.expired ? " expired" : ""}`}>
                  {item.expired ? "Expired" : item.scope === "company" ? "Company evidence" : "Tender file"}
                </span>
              </div>
              <h3>{item.name}</h3>
              <p>{item.description || (item.category ? item.category.replaceAll("_", " ") : "No description")}</p>
              <dl className="document-metadata">
                <div><dt>Uploaded</dt><dd>{new Date(item.uploaded_at).toLocaleDateString()}</dd></div>
                {item.issue_date && <div><dt>Issued</dt><dd>{new Date(`${item.issue_date}T00:00:00`).toLocaleDateString()}</dd></div>}
                {item.expiration_date && <div><dt>Expires</dt><dd>{new Date(`${item.expiration_date}T00:00:00`).toLocaleDateString()}</dd></div>}
                {item.tender_id && <div><dt>Tender</dt><dd><Link to={`/tenders/${item.tender_id}`}>View tender</Link></dd></div>}
              </dl>
              <div className="document-actions">
                <button className="secondary-button" type="button" onClick={() => void download(item.id, item.name)}>
                  Download
                </button>
                <button
                  className="text-button danger-text"
                  type="button"
                  disabled={remove.isPending}
                  onClick={() => confirmDelete(item.id, item.name)}
                >
                  Delete
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
