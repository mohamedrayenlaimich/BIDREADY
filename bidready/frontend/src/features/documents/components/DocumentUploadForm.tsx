import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { getApiErrorMessage } from "../../../lib/api-client";
import { listAllTenders } from "../../tenders/services/tenders";
import { uploadDocument } from "../services/documents";

const categorySchema = z.enum([
  "tax_certificate",
  "company_registration",
  "social_security",
  "financial_statement",
  "insurance",
  "technical_certificate",
  "other",
]);

export function DocumentUploadForm() {
  const formRef = useRef<HTMLFormElement>(null);
  const queryClient = useQueryClient();
  const [scope, setScope] = useState<"company" | "tender">("company");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const tenders = useQuery({
    queryKey: ["tenders", "document-upload"],
    queryFn: listAllTenders,
    enabled: scope === "tender",
  });
  const mutation = useMutation({
    mutationFn: uploadDocument,
    onSuccess: async () => {
      formRef.current?.reset();
      setScope("company");
      setError("");
      setSuccess("Document uploaded securely.");
      await queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
    onError: (cause) => {
      setSuccess("");
      setError(getApiErrorMessage(cause, "Could not upload the document."));
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");
    const form = new FormData(event.currentTarget);
    const file = event.currentTarget.querySelector<HTMLInputElement>('input[name="file"]')?.files?.[0];
    if (!file || file.size === 0) {
      setError("Choose a non-empty PDF, DOCX, or XLSX file.");
      return;
    }
    if (file.size > 20 * 1024 * 1024) {
      setError("Files must not exceed 20 MB.");
      return;
    }

    const request = new FormData();
    request.append("file", file);
    request.append("scope", scope);
    const description = String(form.get("description") ?? "").trim();
    if (description) request.append("description", description);
    if (scope === "company") {
      const category = categorySchema.safeParse(String(form.get("category") ?? ""));
      if (!category.success) {
        setError("Choose a company evidence category.");
        return;
      }
      request.append("category", category.data);
      const issueDate = String(form.get("issue_date") ?? "");
      const expirationDate = String(form.get("expiration_date") ?? "");
      if (issueDate) request.append("issue_date", issueDate);
      if (expirationDate) request.append("expiration_date", expirationDate);
      if (issueDate && expirationDate && expirationDate < issueDate) {
        setError("Expiration date cannot be earlier than issue date.");
        return;
      }
    } else {
      const tenderId = String(form.get("tender_id") ?? "");
      if (!tenderId) {
        setError("Choose a tender for this document.");
        return;
      }
      request.append("tender_id", tenderId);
    }
    mutation.mutate(request);
  }

  return (
    <details className="panel upload-panel" open>
      <summary>Upload a document</summary>
      <form ref={formRef} className="workflow-form upload-form" onSubmit={(event) => void submit(event)}>
        <div className="form-grid">
          <label>
            Document type
            <select
              aria-label="Document type"
              value={scope}
              onChange={(event) => {
                setScope(event.currentTarget.value as "company" | "tender");
                setError("");
              }}
            >
              <option value="company">Reusable company evidence</option>
              <option value="tender">Tender document</option>
            </select>
          </label>
          {scope === "company" ? (
            <>
              <label>
                Evidence category
                <select name="category" required defaultValue="other">
                  <option value="tax_certificate">Tax certificate</option>
                  <option value="company_registration">Company registration</option>
                  <option value="social_security">Social security</option>
                  <option value="financial_statement">Financial statement</option>
                  <option value="insurance">Insurance</option>
                  <option value="technical_certificate">Technical certificate</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <label>Issue date<input name="issue_date" type="date" /></label>
              <label>Expiration date<input name="expiration_date" type="date" /></label>
            </>
          ) : (
            <label>
              Tender
              <select name="tender_id" required defaultValue="">
                <option value="" disabled>Select a tender</option>
                {(tenders.data ?? []).map((tender) => (
                  <option key={tender.id} value={tender.id}>{tender.title}</option>
                ))}
              </select>
            </label>
          )}
          <label>
            File
            <input
              name="file"
              type="file"
              accept=".pdf,.docx,.xlsx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              required
            />
            <span className="field-help">PDF, DOCX, or XLSX · maximum 20 MB</span>
          </label>
          <label>
            Description
            <input name="description" maxLength={2000} />
          </label>
        </div>
        {scope === "tender" && tenders.isError && (
          <div className="form-message error" role="alert">
            {getApiErrorMessage(tenders.error, "Could not load tenders for document upload.")}
          </div>
        )}
        {scope === "tender" && tenders.isSuccess && tenders.data.length === 0 && (
          <p className="field-help">Create a tender before uploading a tender document.</p>
        )}
        {error && <div className="form-message error" role="alert">{error}</div>}
        {success && <div className="form-message success" role="status">{success}</div>}
        <div className="form-actions">
          <button
            className="primary-button"
            type="submit"
            disabled={mutation.isPending || (scope === "tender" && (tenders.isPending || !tenders.data?.length))}
          >
            {mutation.isPending ? "Uploading…" : "Upload document"}
          </button>
        </div>
      </form>
    </details>
  );
}
