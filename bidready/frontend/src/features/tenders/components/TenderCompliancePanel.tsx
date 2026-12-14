import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage, getApiErrorStatus } from "../../../lib/api-client";
import { listDocuments } from "../../documents/services/documents";
import {
  associateEvidence,
  checkCompliance,
  downloadComplianceReport,
  getCompliance,
  reviewCompliance,
  type ComplianceReviewDecision,
  type ComplianceStatus,
  type RequirementCompliance,
} from "../services/compliance";

const statuses: ComplianceStatus[] = [
  "SATISFIED",
  "MISSING",
  "EXPIRED",
  "NEEDS_REVIEW",
  "NOT_APPLICABLE",
];
const categories = [
  "ADMINISTRATIVE",
  "TECHNICAL",
  "FINANCIAL",
  "ELIGIBILITY",
  "LEGAL",
  "SUBMISSION",
  "EVALUATION",
  "OTHER",
];

export function TenderCompliancePanel({ tenderId }: { tenderId: string }) {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<ComplianceStatus | "">("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [selectedDocuments, setSelectedDocuments] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const assessment = useQuery({
    queryKey: ["tender-compliance", tenderId],
    queryFn: () => getCompliance(tenderId),
    retry: false,
  });
  const companyDocuments = useQuery({
    queryKey: ["company-documents"],
    queryFn: () => listDocuments("company"),
  });
  const check = useMutation({
    mutationFn: () => checkCompliance(tenderId),
    onSuccess: async () => {
      setError("");
      setSuccess("Compliance check completed. Review each proposed match before relying on it.");
      await queryClient.invalidateQueries({ queryKey: ["tender-compliance", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not check tender compliance.")),
  });
  const review = useMutation({
    mutationFn: ({
      update,
    }: {
      requirementId: string;
      update: Parameters<typeof reviewCompliance>[1];
    }) => reviewCompliance(assessment.data!.id, update),
    onSuccess: async () => {
      setError("");
      setSuccess("Compliance review saved.");
      await queryClient.invalidateQueries({ queryKey: ["tender-compliance", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not save the compliance review.")),
  });
  const associate = useMutation({
    mutationFn: ({
      requirementId,
      documentId,
    }: {
      requirementId: string;
      documentId: string;
    }) => associateEvidence(requirementId, documentId),
    onSuccess: async () => {
      setError("");
      setSuccess("Evidence associated and flagged for human review.");
      await queryClient.invalidateQueries({ queryKey: ["tender-compliance", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not associate this evidence.")),
  });

  async function downloadReport() {
    try {
      const file = await downloadComplianceReport(tenderId);
      const url = URL.createObjectURL(file);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `bidready-compliance-${tenderId}.pdf`;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (cause) {
      setError(getApiErrorMessage(cause, "Could not download the compliance report."));
    }
  }

  function submitReview(
    item: RequirementCompliance,
    decision: ComplianceReviewDecision,
    matchId?: string,
  ) {
    review.mutate({
      requirementId: item.requirement_id,
      update: {
        requirement_id: item.requirement_id,
        decision,
        ...(matchId ? { match_id: matchId } : {}),
        ...(reasons[item.requirement_id]?.trim()
          ? { reason: reasons[item.requirement_id].trim() }
          : {}),
      },
    });
  }

  const missingAssessment = assessment.isError && getApiErrorStatus(assessment.error) === 404;
  const visibleItems = (assessment.data?.items ?? []).filter(
    (item) =>
      (!statusFilter || item.status === statusFilter) &&
      (!categoryFilter || item.category === categoryFilter),
  );
  const busy = check.isPending || review.isPending || associate.isPending;

  return (
    <section className="panel compliance-panel" aria-labelledby="compliance-heading">
      <header className="analysis-heading">
        <div>
          <p className="eyebrow">EVIDENCE MATCHING</p>
          <h2 id="compliance-heading">Compliance review</h2>
          <p className="page-description">
            Compare verified tender requirements with company documents. Automated matches are suggestions, not legal certification.
          </p>
        </div>
        <div className="form-actions">
          {assessment.data && (
            <button type="button" className="secondary-button" onClick={() => void downloadReport()}>
              Download PDF report
            </button>
          )}
          <button
            type="button"
            className="primary-button"
            disabled={check.isPending}
            onClick={() => check.mutate()}
          >
            {check.isPending ? "Checking documents…" : missingAssessment ? "Run compliance check" : "Run again"}
          </button>
        </div>
      </header>

      {assessment.isPending && <p className="field-help" role="status">Loading compliance assessment…</p>}
      {assessment.isError && !missingAssessment && (
        <div className="form-message error" role="alert">
          {getApiErrorMessage(assessment.error, "Could not load compliance assessment.")}
        </div>
      )}
      {missingAssessment && (
        <p className="field-help">No compliance check has been run for this tender.</p>
      )}
      {error && <div className="form-message error" role="alert">{error}</div>}
      {success && <div className="form-message success" role="status">{success}</div>}

      {assessment.data && (
        <>
          <div className="compliance-summary" aria-label="Compliance summary">
            <Summary label="Total requirements" value={assessment.data.summary.total_requirements} />
            <Summary label="Satisfied" value={assessment.data.summary.satisfied} />
            <Summary label="Missing" value={assessment.data.summary.missing} />
            <Summary label="Expired" value={assessment.data.summary.expired} />
            <Summary label="Needs review" value={assessment.data.summary.needs_review} />
            <Summary label="Not applicable" value={assessment.data.summary.not_applicable} />
          </div>
          <div className="compliance-progress">
            <div className="compliance-progress-label">
              <span>Reviewed evidence progress</span>
              <strong>{assessment.data.summary.progress_percent}%</strong>
            </div>
            <progress
              max={100}
              value={assessment.data.summary.progress_percent}
              aria-label="Reviewed evidence progress"
            />
          </div>
          {assessment.data.warnings.map((warning) => (
            <p className="analysis-warning" key={warning} role="status">{warning}</p>
          ))}
          <div className="compliance-filters">
            <label>
              Filter by status
              <select
                aria-label="Filter by compliance status"
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.currentTarget.value as ComplianceStatus | "")}
              >
                <option value="">All statuses</option>
                {statuses.map((status) => <option key={status} value={status}>{status.replaceAll("_", " ")}</option>)}
              </select>
            </label>
            <label>
              Filter by category
              <select
                aria-label="Filter by requirement category"
                value={categoryFilter}
                onChange={(event) => setCategoryFilter(event.currentTarget.value)}
              >
                <option value="">All categories</option>
                {categories.map((category) => <option key={category}>{category}</option>)}
              </select>
            </label>
          </div>
          {visibleItems.length === 0 && (
            <div className="empty-panel analysis-empty">
              <h3>{assessment.data.items.length ? "No requirements match these filters" : "No extracted requirements"}</h3>
              <p>{assessment.data.items.length ? "Choose another status or category." : "Run tender analysis and review its evidence-backed requirements first."}</p>
            </div>
          )}
          <div className="requirement-list">
            {visibleItems.map((item) => (
              <ComplianceItemCard
                key={item.id}
                item={item}
                companyDocuments={companyDocuments.data ?? []}
                selectedDocument={selectedDocuments[item.requirement_id] ?? ""}
                reason={reasons[item.requirement_id] ?? ""}
                disabled={busy}
                onReasonChange={(value) =>
                  setReasons((current) => ({ ...current, [item.requirement_id]: value }))
                }
                onDocumentChange={(value) =>
                  setSelectedDocuments((current) => ({ ...current, [item.requirement_id]: value }))
                }
                onReview={(decision, matchId) => submitReview(item, decision, matchId)}
                onAssociate={() => {
                  const documentId = selectedDocuments[item.requirement_id];
                  if (documentId) associate.mutate({ requirementId: item.requirement_id, documentId });
                }}
              />
            ))}
          </div>
          <p className="compliance-disclaimer">
            This report and assessment are assistance tools and do not constitute legal certification or guarantee tender eligibility.
          </p>
        </>
      )}
    </section>
  );
}

function Summary({ label, value }: { label: string; value: number }) {
  return (
    <div className="compliance-summary-card">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function ComplianceItemCard({
  item,
  companyDocuments,
  selectedDocument,
  reason,
  disabled,
  onReasonChange,
  onDocumentChange,
  onReview,
  onAssociate,
}: {
  item: RequirementCompliance;
  companyDocuments: Awaited<ReturnType<typeof listDocuments>>;
  selectedDocument: string;
  reason: string;
  disabled: boolean;
  onReasonChange: (value: string) => void;
  onDocumentChange: (value: string) => void;
  onReview: (decision: ComplianceReviewDecision, matchId?: string) => void;
  onAssociate: () => void;
}) {
  return (
    <article className={`requirement-card compliance-item status-${item.status.toLowerCase()}`}>
      <div className="requirement-card-heading">
        <div>
          <span className="status-badge">{item.category}</span>
          <span className={`status-badge compliance-status-${item.status.toLowerCase()}`}>
            {item.status.replaceAll("_", " ")}
          </span>
          <span className="requirement-mandatory">{item.mandatory ? "Mandatory" : "Optional"}</span>
        </div>
      </div>
      <h4>{item.title}</h4>
      <p className="requirement-description">{item.description}</p>
      <p className="field-help">{item.explanation}</p>

      {item.tender_evidence.map((source) => (
        <details className="evidence-viewer" key={source.id}>
          <summary>
            Tender evidence · {source.document_name}
            {source.page_number ? ` · page ${source.page_number}` : ""}
          </summary>
          {source.section_heading && <p className="field-help">{source.section_heading}</p>}
          <blockquote>{source.evidence_excerpt}</blockquote>
        </details>
      ))}

      <div className="compliance-matches">
        <h5>Company evidence candidates</h5>
        {item.matches.length === 0 && <p className="field-help">No candidate evidence is associated.</p>}
        {item.matches.map((match) => (
          <div className="compliance-match" key={match.id}>
            <div className="compliance-match-heading">
              <strong>{match.document_name}</strong>
              <span className={`status-badge compliance-status-${match.status}`}>
                {match.status}
              </span>
              <span className="confidence-label">{Math.round(match.score * 100)}% match score</span>
            </div>
            <p className="requirement-description">{match.explanation}</p>
            <p className="field-help">
              {match.category || "Uncategorized"} · {match.evidence_status}
              {match.expiration_date ? ` · expires ${match.expiration_date}` : ""}
              {match.page_number ? ` · page ${match.page_number}` : ""}
            </p>
            {match.source_excerpt && <blockquote className="compliance-excerpt">{match.source_excerpt}</blockquote>}
            {match.status !== "rejected" && (
              <div className="requirement-actions">
                {match.status === "suggested" && (
                  <button type="button" className="secondary-button" disabled={disabled} onClick={() => onReview("ACCEPT_MATCH", match.id)}>
                    Accept evidence
                  </button>
                )}
                {match.evidence_status === "EXPIRED" && (
                  <button type="button" className="text-button" disabled={disabled} onClick={() => onReview("CONFIRM_EXPIRED", match.id)}>
                    Confirm expired
                  </button>
                )}
                <button type="button" className="text-button" disabled={disabled} onClick={() => onReview("REJECT_MATCH", match.id)}>
                  Reject match
                </button>
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="compliance-association">
        <label>
          Associate another company document
          <select
            aria-label={`Evidence document for ${item.title}`}
            value={selectedDocument}
            onChange={(event) => onDocumentChange(event.currentTarget.value)}
          >
            <option value="">Choose a company document</option>
            {companyDocuments.map((document) => (
              <option key={document.id} value={document.id}>{document.name}</option>
            ))}
          </select>
        </label>
        <button type="button" className="secondary-button" disabled={disabled || !selectedDocument} onClick={onAssociate}>
          Associate document
        </button>
      </div>
      <label className="compliance-reason">
        Reviewer reason or note
        <textarea
          value={reason}
          maxLength={4000}
          rows={2}
          onChange={(event) => onReasonChange(event.currentTarget.value)}
          placeholder="Required to mark a requirement not applicable."
        />
      </label>
      <div className="requirement-actions">
        <button type="button" className="text-button" disabled={disabled} onClick={() => onReview("MARK_MISSING")}>
          Mark missing
        </button>
        <button
          type="button"
          className="text-button"
          disabled={disabled || !reason.trim()}
          onClick={() => onReview("NOT_APPLICABLE")}
        >
          Mark not applicable
        </button>
        {reason.trim() && (
          <button type="button" className="text-button" disabled={disabled} onClick={() => onReview("ADD_NOTE")}>
            Save note
          </button>
        )}
      </div>
      {item.reviews.length > 0 && (
        <p className="field-help">
          Last reviewed by {item.reviews[item.reviews.length - 1]?.reviewer_id} ·{" "}
          {new Date(item.reviews[item.reviews.length - 1]!.reviewed_at).toLocaleString()}
        </p>
      )}
    </article>
  );
}
