import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { getApiErrorMessage, getApiErrorStatus } from "../../../lib/api-client";
import {
  downloadDocument,
  listDocuments,
} from "../../documents/services/documents";
import {
  getAnalysis,
  listRequirements,
  setRequirementReview,
  startAnalysis,
  updateRequirement,
  type RequirementCategory,
  type TenderRequirement,
} from "../services/analysis";

const categories: RequirementCategory[] = [
  "ADMINISTRATIVE",
  "TECHNICAL",
  "FINANCIAL",
  "ELIGIBILITY",
  "LEGAL",
  "SUBMISSION",
  "EVALUATION",
];

const statusLabels = {
  PENDING: "Queued",
  PROCESSING: "Processing",
  COMPLETED: "Completed",
  FAILED: "Failed",
} as const;

const evidenceQualityLabels = {
  exact: "exact quote",
  reconstructed: "reconstructed text — verify layout",
  ocr: "OCR text — verify scan",
  incomplete: "partial sentence — review context",
} as const;

const actorLabels: Record<string, string> = {
  bidder: "Bidder",
  candidate: "Candidate",
  selected_bidder: "Selected bidder",
  contractor: "Contractor",
  supplier: "Supplier",
  contracting_authority: "Contracting authority",
  evaluation_committee: "Evaluation committee",
};

const lifecycleLabels: Record<string, string> = {
  pre_submission: "Before submission",
  submission: "Submission",
  bid_validity: "Bid validity",
  evaluation: "Evaluation",
  award: "Award",
  post_award: "After award",
  delivery: "Delivery",
  inspection: "Inspection/testing",
  acceptance: "Acceptance",
  warranty: "Warranty",
};

function reviewConfidenceLabel(requirement: TenderRequirement): string | null {
  const scores = [
    requirement.extraction_confidence,
    requirement.classification_confidence,
    requirement.confidence,
  ].filter((score): score is number => typeof score === "number");
  if (scores.length === 0) return null;
  const lowest = Math.min(...scores);
  if (lowest >= 0.8) return "High confidence";
  if (lowest >= 0.6) return "Medium confidence";
  return "Low confidence";
}

export function TenderAnalysisPanel({ tenderId }: { tenderId: string }) {
  const queryClient = useQueryClient();
  const [category, setCategory] = useState<RequirementCategory | "">("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const documents = useQuery({
    queryKey: ["documents", "tender", tenderId],
    queryFn: () => listDocuments("tender", tenderId),
  });
  const analysis = useQuery({
    queryKey: ["tender-analysis", tenderId],
    queryFn: () => getAnalysis(tenderId),
    retry: false,
    refetchInterval: (query) =>
      ["PENDING", "PROCESSING"].includes(query.state.data?.status ?? "")
        ? 1500
        : false,
  });
  const requirements = useQuery({
    queryKey: ["tender-requirements", tenderId],
    queryFn: () => listRequirements(tenderId),
    enabled: analysis.data?.status === "COMPLETED",
  });
  const start = useMutation({
    mutationFn: () => startAnalysis(tenderId),
    onSuccess: async () => {
      setError("");
      setSuccess("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["tender-analysis", tenderId] }),
        queryClient.invalidateQueries({ queryKey: ["tender-requirements", tenderId] }),
      ]);
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not start analysis.")),
  });
  const review = useMutation({
    mutationFn: ({
      requirementId,
      action,
    }: {
      requirementId: string;
      action: "validate" | "reject" | "needs-review";
    }) => setRequirementReview(requirementId, action),
    onSuccess: async (_, variables) => {
      setError("");
      setSuccess(
        variables.action === "validate"
          ? "Requirement verified."
          : variables.action === "reject"
            ? "Requirement rejected."
            : "Requirement marked for review.",
      );
      await queryClient.invalidateQueries({ queryKey: ["tender-requirements", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not update review status.")),
  });
  const edit = useMutation({
    mutationFn: ({
      requirementId,
      updates,
    }: {
      requirementId: string;
      updates: Parameters<typeof updateRequirement>[1];
    }) => updateRequirement(requirementId, updates),
    onSuccess: async () => {
      setError("");
      setSuccess("Requirement changes saved. Review status reset to Needs review.");
      await queryClient.invalidateQueries({ queryKey: ["tender-requirements", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not save requirement.")),
  });

  async function download(documentId: string, name: string) {
    try {
      const blob = await downloadDocument(documentId);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = name;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (cause) {
      setError(getApiErrorMessage(cause, "Could not download the source document."));
    }
  }

  const analysisMissing = analysis.isError && getApiErrorStatus(analysis.error) === 404;
  const visibleRequirements = (requirements.data ?? []).filter(
    (requirement) => !category || requirement.category === category,
  );

  return (
    <section className="panel analysis-panel" aria-labelledby="analysis-heading">
      <header className="analysis-heading">
        <div>
          <p className="eyebrow">DOCUMENTS & REQUIREMENTS</p>
          <h2 id="analysis-heading">Tender analysis</h2>
          <p className="page-description">
            Extracted items remain unverified until a person reviews their source evidence.
          </p>
        </div>
        <Link className="secondary-button" to="/documents">Manage documents</Link>
      </header>

      <div className="analysis-documents">
        <div className="analysis-section-heading">
          <h3>Tender documents</h3>
          {documents.isSuccess && <span>{documents.data.length} uploaded</span>}
        </div>
        {documents.isPending && <p className="field-help" role="status">Loading documents…</p>}
        {documents.isError && (
          <div className="form-message error" role="alert">
            {getApiErrorMessage(documents.error, "Could not load tender documents.")}
          </div>
        )}
        {documents.isSuccess && documents.data.length === 0 && (
          <p className="field-help">Upload a PDF, DOCX, or XLSX file in the document library to begin.</p>
        )}
        {documents.isSuccess && documents.data.length > 0 && (
          <ul className="analysis-document-list">
            {documents.data.map((document) => (
              <li key={document.id}>
                <span className="document-type-icon">▤</span>
                <span className="analysis-document-name">{document.name}</span>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => void download(document.id, document.name)}
                >
                  Download
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="analysis-status">
        <div>
          <h3>Analysis status</h3>
          {analysis.isPending && <p className="field-help" role="status">Checking analysis status…</p>}
          {analysisMissing && <p className="field-help">No analysis has been run for this tender.</p>}
          {analysis.isError && !analysisMissing && (
            <p className="form-message error" role="alert">
              {getApiErrorMessage(analysis.error, "Could not load analysis status.")}
            </p>
          )}
          {analysis.data && (
            <>
              <span className={`status-badge analysis-status-${analysis.data.status.toLowerCase()}`}>
                {statusLabels[analysis.data.status]}
              </span>
              <p className="field-help">
                {analysis.data.status === "PENDING" && "Waiting for a worker to pick up this analysis."}
                {analysis.data.status === "PROCESSING" && "Reading source files and checking evidence…"}
                {analysis.data.status === "COMPLETED" && `${analysis.data.requirement_count} evidence-backed items found. Provider: ${analysis.data.provider}.`}
                {analysis.data.status === "FAILED" && (analysis.data.error_message || "Analysis failed.")}
              </p>
              {analysis.data.warnings.map((warning) => (
                <p className="analysis-warning" key={warning} role="status">{warning}</p>
              ))}
            </>
          )}
        </div>
        <button
          type="button"
          className="primary-button"
          disabled={start.isPending || !documents.data?.length || (analysis.data?.status === "PENDING" || analysis.data?.status === "PROCESSING")}
          onClick={() => start.mutate()}
        >
          {start.isPending ? "Queueing…" : analysis.data?.status === "FAILED" ? "Retry analysis" : "Start analysis"}
        </button>
      </div>

      {error && <div className="form-message error" role="alert">{error}</div>}
      {success && <div className="form-message success" role="status">{success}</div>}

      {analysis.data?.status === "COMPLETED" && (
        <div className="requirements-section">
          <div className="analysis-section-heading">
            <div>
              <h3>Extracted requirements</h3>
              <p className="field-help">Evidence is quoted from the original document. Confirm only after reviewing it.</p>
            </div>
            <label>
              <span className="sr-only">Filter by requirement category</span>
              <select
                aria-label="Filter by requirement category"
                value={category}
                onChange={(event) => setCategory(event.currentTarget.value as RequirementCategory | "")}
              >
                <option value="">All categories</option>
                {categories.map((option) => (
                  <option key={option} value={option}>{option}</option>
                ))}
              </select>
            </label>
          </div>
          {requirements.isPending && <p className="field-help" role="status">Loading extracted requirements…</p>}
          {requirements.isError && (
            <div className="form-message error" role="alert">
              {getApiErrorMessage(requirements.error, "Could not load requirements.")}
            </div>
          )}
          {requirements.isSuccess && visibleRequirements.length === 0 && (
            <div className="empty-panel analysis-empty">
              <h3>{requirements.data.length ? "No requirements in this category" : "No requirements identified"}</h3>
              <p>{requirements.data.length ? "Choose another category to review." : "No requirement-like statements with verifiable evidence were found in the uploaded documents."}</p>
            </div>
          )}
          <div className="requirement-list">
            {visibleRequirements.map((requirement) => (
              <RequirementCard
                key={requirement.id}
                requirement={requirement}
                disabled={review.isPending || edit.isPending}
                onReview={(action) => review.mutate({ requirementId: requirement.id, action })}
                onSave={(updates) => edit.mutate({ requirementId: requirement.id, updates })}
              />
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

function RequirementCard({
  requirement,
  disabled,
  onReview,
  onSave,
}: {
  requirement: TenderRequirement;
  disabled: boolean;
  onReview: (action: "validate" | "reject" | "needs-review") => void;
  onSave: (updates: Parameters<typeof updateRequirement>[1]) => void;
}) {
  const [editing, setEditing] = useState(false);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    onSave({
      title: String(form.get("title") ?? ""),
      description: String(form.get("description") ?? ""),
      category: String(form.get("category") ?? requirement.category) as RequirementCategory,
      mandatory: form.get("mandatory") === "on",
    });
    setEditing(false);
  }

  const confidenceLabel = reviewConfidenceLabel(requirement);
  const evidenceQualityLabel = requirement.evidence_quality
    ? evidenceQualityLabels[requirement.evidence_quality]
    : null;
  const contextParts = [
    requirement.actor && requirement.actor !== "unknown"
      ? actorLabels[requirement.actor] ?? requirement.actor.replaceAll("_", " ")
      : null,
    requirement.lifecycle_stage && requirement.lifecycle_stage !== "unknown"
      ? lifecycleLabels[requirement.lifecycle_stage] ?? requirement.lifecycle_stage.replaceAll("_", " ")
      : null,
  ].filter(Boolean);
  const warnings = requirement.warnings ?? [];

  return (
    <article className={`requirement-card review-${requirement.review_status.toLowerCase()}`}>
      <div className="requirement-card-heading">
        <div>
          {requirement.requirement_code && (
            <span className="status-badge">{requirement.requirement_code}</span>
          )}
          <span className="status-badge">{requirement.category}</span>
          <span className={`status-badge review-badge review-${requirement.review_status.toLowerCase()}`}>
            {requirement.review_status.replaceAll("_", " ")}
          </span>
          <span className="requirement-mandatory">
            {requirement.obligation_type === "conditional"
              ? "Conditional"
              : requirement.obligation_type === "evaluation"
                ? "Evaluation criterion"
                : requirement.obligation_type === "contractual"
                  ? "Contractual"
                  : requirement.obligation_type === "optional"
                    ? "Optional"
                    : requirement.mandatory
                      ? "Mandatory"
                      : "Optional / unclear"}
          </span>
        </div>
        <div className="requirement-quality">
          {evidenceQualityLabel && (
            <span className="confidence-label">Evidence: {evidenceQualityLabel}</span>
          )}
          {confidenceLabel && (
            <span className="confidence-label" aria-label={`Review confidence: ${confidenceLabel}`}>
              {confidenceLabel}
            </span>
          )}
        </div>
      </div>
      {contextParts.length > 0 && (
        <p className="field-help requirement-context">{contextParts.join(" · ")}</p>
      )}
      {warnings.length > 0 && (
        <ul className="analysis-warning requirement-warnings" aria-label="Review warnings">
          {warnings.map((warning) => <li key={warning}>{warning}</li>)}
        </ul>
      )}
      {editing ? (
        <form className="requirement-edit-form" onSubmit={(event) => void submit(event)}>
          <label>Title<input name="title" defaultValue={requirement.title} required maxLength={300} /></label>
          <label>Description<textarea name="description" rows={3} defaultValue={requirement.description} required maxLength={20_000} /></label>
          <label>
            Category
            <select name="category" defaultValue={requirement.category}>
              {categories.map((option) => <option key={option} value={option}>{option}</option>)}
            </select>
          </label>
          <label className="requirement-mandatory-input">
            <input name="mandatory" type="checkbox" defaultChecked={requirement.mandatory} />
            Mandatory requirement
          </label>
          <div className="requirement-actions">
            <button type="button" className="secondary-button" onClick={() => setEditing(false)}>Cancel</button>
            <button type="submit" className="primary-button" disabled={disabled}>Save edits</button>
          </div>
        </form>
      ) : (
        <>
          <h4>{requirement.title}</h4>
          {requirement.description.trim() !== requirement.title.trim() && (
            <p className="requirement-description">{requirement.description}</p>
          )}
          {requirement.condition_text && (
            <p className="field-help">{requirement.condition_text}</p>
          )}
        </>
      )}
      {requirement.evidence.map((evidence) => (
        <details className="evidence-viewer" key={evidence.id}>
          <summary>
            Source evidence · {evidence.document_name}
            {evidence.page_number !== null ? ` · page ${evidence.page_number}` : ""}
          </summary>
          {evidence.section_heading && <p className="field-help">Section: {evidence.section_heading}</p>}
          <blockquote>{evidence.evidence_excerpt}</blockquote>
        </details>
      ))}
      {!editing && (
        <div className="requirement-actions">
          <button type="button" className="secondary-button" disabled={disabled} onClick={() => setEditing(true)}>Edit</button>
          <button type="button" className="secondary-button" disabled={disabled} onClick={() => onReview("needs-review")}>Needs review</button>
          <button type="button" className="text-button danger-text" disabled={disabled} onClick={() => onReview("reject")}>Reject</button>
          <button type="button" className="primary-button" disabled={disabled} onClick={() => onReview("validate")}>Confirm evidence</button>
        </div>
      )}
    </article>
  );
}
