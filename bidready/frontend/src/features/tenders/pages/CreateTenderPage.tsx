import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";
import { getApiErrorMessage } from "../../../lib/api-client";
import { createTender } from "../services/tenders";

const formSchema = z.object({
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
  status: z.enum(["draft", "under_review", "in_progress", "ready", "submitted", "archived"]),
});

export function CreateTenderPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [error, setError] = useState("");
  const mutation = useMutation({
    mutationFn: createTender,
    onSuccess: async (tender) => {
      await queryClient.invalidateQueries({ queryKey: ["tenders"] });
      navigate(`/tenders/${tender.id}`, { replace: true });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not create the tender.")),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const form = new FormData(event.currentTarget);
    const values = formSchema.safeParse({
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
    if (!values.success) {
      setError(values.error.issues[0]?.message ?? "Check the tender details and try again.");
      return;
    }
    const data = values.data;
    const deadline = data.submission_deadline
      ? new Date(data.submission_deadline).toISOString()
      : null;
    mutation.mutate({
      title: data.title,
      reference_number: data.reference_number || null,
      issuing_authority: data.issuing_authority || null,
      description: data.description || null,
      published_on: data.published_on || null,
      submission_deadline: deadline,
      estimated_budget: data.estimated_budget || null,
      currency: data.currency,
      source_url: data.source_url || null,
      status: data.status,
    });
  }

  return (
    <section className="page-wrap">
      <header className="page-heading">
        <div>
          <p className="eyebrow">OPPORTUNITY PIPELINE</p>
          <h1>Create tender</h1>
          <p className="page-description">Enter details from the published procurement notice.</p>
        </div>
        <Link className="text-link" to="/tenders">Back to tenders</Link>
      </header>
      <form className="panel workflow-form" onSubmit={(event) => void submit(event)}>
        <label>
          Title
          <input name="title" required maxLength={300} />
        </label>
        <div className="form-grid">
          <label>
            Reference number
            <input name="reference_number" maxLength={120} />
          </label>
          <label>
            Contracting authority
            <input name="issuing_authority" maxLength={200} />
          </label>
          <label>
            Publication date
            <input name="published_on" type="date" />
          </label>
          <label>
            Submission deadline
            <input name="submission_deadline" type="datetime-local" />
          </label>
          <label>
            Estimated budget
            <input name="estimated_budget" type="number" min="0" step="0.01" />
          </label>
          <label>
            Currency
            <input name="currency" defaultValue="TND" maxLength={3} required />
          </label>
          <label>
            Status
            <select name="status" defaultValue="draft">
              <option value="draft">Draft</option>
              <option value="under_review">Under review</option>
              <option value="in_progress">In progress</option>
              <option value="ready">Ready</option>
              <option value="submitted">Submitted</option>
              <option value="archived">Archived</option>
            </select>
          </label>
          <label>
            Source URL
            <input name="source_url" type="url" maxLength={2048} />
          </label>
        </div>
        <label>
          Description
          <textarea name="description" rows={5} maxLength={20_000} />
        </label>
        {error && <div className="form-message error" role="alert">{error}</div>}
        <div className="form-actions">
          <Link className="secondary-button" to="/tenders">Cancel</Link>
          <button className="primary-button" type="submit" disabled={mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save tender"}
          </button>
        </div>
      </form>
    </section>
  );
}
