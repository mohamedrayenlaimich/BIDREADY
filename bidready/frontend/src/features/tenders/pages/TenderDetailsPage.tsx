import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { z } from "zod";
import { getApiErrorMessage } from "../../../lib/api-client";
import { TenderCompliancePanel } from "../components/TenderCompliancePanel";
import { TenderAnalysisPanel } from "../components/TenderAnalysisPanel";
import { TenderBidAssistantPanel } from "../components/TenderBidAssistantPanel";
import { getTender, updateTender, type TenderStatus } from "../services/tenders";

const statuses: TenderStatus[] = [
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
const labels: Record<string, string> = {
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

const updateSchema = z.object({
  title: z.string().trim().min(1, "Enter a tender title.").max(300),
  reference_number: z.string().trim().max(120),
  issuing_authority: z.string().trim().max(200),
  description: z.string().trim().max(20_000),
  published_on: z.string(),
  submission_deadline: z.string(),
  estimated_budget: z.string().refine((value) => !value || (Number.isFinite(Number(value)) && Number(value) >= 0), "Enter a valid non-negative budget."),
  currency: z.string().regex(/^[A-Z]{3}$/, "Enter a 3-letter currency code."),
  source_url: z.union([
    z.literal(""),
    z.url().refine((value) => ["http:", "https:"].includes(new URL(value).protocol)),
  ]),
  status: z.enum(["draft", "under_review", "in_progress", "ready", "submitted", "archived", "active", "awarded", "lost"]),
});

export function TenderDetailsPage() {
  const { tenderId = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const tender = useQuery({
    queryKey: ["tender", tenderId],
    queryFn: () => getTender(tenderId),
    enabled: Boolean(tenderId),
  });
  const update = useMutation({
    mutationFn: (data: Parameters<typeof updateTender>[1]) => updateTender(tenderId, data),
    onSuccess: async (data) => {
      queryClient.setQueryData(["tender", tenderId], data);
      await queryClient.invalidateQueries({ queryKey: ["tenders"] });
      setError("");
      setMessage("Tender details saved.");
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not update the tender.")),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    const form = new FormData(event.currentTarget);
    const parsed = updateSchema.safeParse({
      title: String(form.get("title") ?? ""),
      reference_number: String(form.get("reference_number") ?? ""),
      issuing_authority: String(form.get("issuing_authority") ?? ""),
      description: String(form.get("description") ?? ""),
      published_on: String(form.get("published_on") ?? ""),
      submission_deadline: String(form.get("submission_deadline") ?? ""),
      estimated_budget: String(form.get("estimated_budget") ?? ""),
      currency: String(form.get("currency") ?? "").toUpperCase(),
      source_url: String(form.get("source_url") ?? ""),
      status: String(form.get("status") ?? "draft"),
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? "Check the tender details.");
      return;
    }
    update.mutate({
      title: parsed.data.title,
      reference_number: parsed.data.reference_number || null,
      issuing_authority: parsed.data.issuing_authority || null,
      description: parsed.data.description || null,
      published_on: parsed.data.published_on || null,
      submission_deadline: parsed.data.submission_deadline
        ? new Date(parsed.data.submission_deadline).toISOString()
        : null,
      estimated_budget: parsed.data.estimated_budget || null,
      currency: parsed.data.currency,
      source_url: parsed.data.source_url || null,
      status: parsed.data.status,
    });
  }

  if (tender.isPending) return <section className="page-wrap"><div className="empty-panel" role="status">Loading tender…</div></section>;
  if (tender.isError || !tender.data) {
    return (
      <section className="page-wrap">
        <div className="form-message error" role="alert">
          {getApiErrorMessage(tender.error, "Could not load this tender.")}
        </div>
        <Link className="text-link" to="/tenders">Back to tenders</Link>
      </section>
    );
  }

  const value = tender.data;
  const deadlineInput = value.submission_deadline
    ? new Date(new Date(value.submission_deadline).getTime() - new Date(value.submission_deadline).getTimezoneOffset() * 60_000)
        .toISOString()
        .slice(0, 16)
    : "";

  return (
    <section className="page-wrap">
      <header className="page-heading">
        <div>
          <p className="eyebrow">TENDER DETAILS · {labels[value.status]}</p>
          <h1>{value.title}</h1>
          <p className="page-description">
            {value.reference_number || "No reference number"} · Deadline {value.submission_deadline
              ? new Date(value.submission_deadline).toLocaleString()
              : "Not set"}
          </p>
        </div>
        <Link className="text-link" to="/tenders">Back to tenders</Link>
      </header>
      <form className="panel workflow-form" onSubmit={(event) => void submit(event)}>
        <label>Title<input name="title" defaultValue={value.title} required maxLength={300} /></label>
        <div className="form-grid">
          <label>Reference number<input name="reference_number" defaultValue={value.reference_number ?? ""} maxLength={120} /></label>
          <label>Contracting authority<input name="issuing_authority" defaultValue={value.issuing_authority ?? ""} maxLength={200} /></label>
          <label>Publication date<input aria-label="Publication date" name="published_on" type="date" defaultValue={value.published_on ?? ""} /></label>
          <label>Submission deadline<input aria-label="Submission deadline" name="submission_deadline" type="datetime-local" defaultValue={deadlineInput} /></label>
          <label>Estimated budget<input aria-label="Estimated budget" name="estimated_budget" type="number" min="0" step="0.01" defaultValue={value.estimated_budget ?? ""} /></label>
          <label>Currency<input aria-label="Currency" name="currency" defaultValue={value.currency} maxLength={3} required /></label>
          <label>Source URL<input aria-label="Source URL" name="source_url" type="url" defaultValue={value.source_url ?? ""} maxLength={2048} /></label>
          <label>Status
            <select name="status" defaultValue={value.status}>
              {statuses.map((status) => <option key={status} value={status}>{labels[status]}</option>)}
            </select>
          </label>
        </div>
        <label>Description<textarea name="description" rows={5} defaultValue={value.description ?? ""} maxLength={20_000} /></label>
        {error && <div className="form-message error" role="alert">{error}</div>}
        {message && <div className="form-message success" role="status">{message}</div>}
        <div className="form-actions">
          <button className="secondary-button" type="button" onClick={() => navigate("/documents")}>
            Document library
          </button>
          <button className="primary-button" type="submit" disabled={update.isPending}>
            {update.isPending ? "Saving…" : "Save changes"}
          </button>
        </div>
      </form>
      <TenderAnalysisPanel tenderId={tenderId} />
      <TenderCompliancePanel tenderId={tenderId} />
      <TenderBidAssistantPanel tenderId={tenderId} />
    </section>
  );
}
