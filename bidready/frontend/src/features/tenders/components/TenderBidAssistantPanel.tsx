import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../lib/api-client";
import {
  approveBidResponse,
  exportTenderProposal,
  generateBidResponses,
  generateTenderProposal,
  getTenderProposal,
  listBidResponses,
  rejectBidResponse,
  updateBidResponse,
  type BidResponseItem,
  type ExportFormat,
  type ExportKind,
} from "../services/bidAssistant";

export function TenderBidAssistantPanel({ tenderId }: { tenderId: string }) {
  const queryClient = useQueryClient();
  const [draftEdits, setDraftEdits] = useState<Record<string, string>>({});
  const [noteEdits, setNoteEdits] = useState<Record<string, string>>({});
  const [activeSectionKey, setActiveSectionKey] = useState<string>("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const responsesQuery = useQuery({
    queryKey: ["tender-bid-responses", tenderId],
    queryFn: () => listBidResponses(tenderId),
  });

  const proposalQuery = useQuery({
    queryKey: ["tender-proposal", tenderId],
    queryFn: () => getTenderProposal(tenderId),
  });

  const generateDrafts = useMutation({
    mutationFn: (requirementIds?: string[]) => generateBidResponses(tenderId, requirementIds),
    onSuccess: async () => {
      setError("");
      setSuccess("Draft responses generated. Review and approve each response before export.");
      await queryClient.invalidateQueries({ queryKey: ["tender-bid-responses", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not generate draft responses.")),
  });

  const saveEdit = useMutation({
    mutationFn: ({ responseId, draftText, reviewNotes }: { responseId: string; draftText: string; reviewNotes?: string }) =>
      updateBidResponse(responseId, { draft_text: draftText, review_notes: reviewNotes }),
    onSuccess: async () => {
      setError("");
      setSuccess("Response draft saved for human review.");
      await queryClient.invalidateQueries({ queryKey: ["tender-bid-responses", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not save response edits.")),
  });

  const approve = useMutation({
    mutationFn: ({ responseId, notes }: { responseId: string; notes?: string }) =>
      approveBidResponse(responseId, notes),
    onSuccess: async () => {
      setError("");
      setSuccess("Response approved and included in the bid preparation package.");
      await queryClient.invalidateQueries({ queryKey: ["tender-bid-responses", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not approve this response.")),
  });

  const reject = useMutation({
    mutationFn: ({ responseId, notes }: { responseId: string; notes?: string }) =>
      rejectBidResponse(responseId, notes),
    onSuccess: async () => {
      setError("");
      setSuccess("Response rejected.");
      await queryClient.invalidateQueries({ queryKey: ["tender-bid-responses", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not reject this response.")),
  });

  const generateProposal = useMutation({
    mutationFn: () => generateTenderProposal(tenderId),
    onSuccess: async (data) => {
      setError("");
      setSuccess("Draft proposal sections assembled from verified company data.");
      if (data.sections.length > 0 && !activeSectionKey) {
        setActiveSectionKey(data.sections[0].section_key);
      }
      await queryClient.invalidateQueries({ queryKey: ["tender-proposal", tenderId] });
    },
    onError: (cause) => setError(getApiErrorMessage(cause, "Could not generate proposal sections.")),
  });

  async function handleExport(format: ExportFormat, kind: ExportKind) {
    try {
      setError("");
      const blob = await exportTenderProposal(tenderId, format, kind);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `bidready-${kind}-${tenderId}.${format}`;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (cause) {
      setError(getApiErrorMessage(cause, `Could not export ${kind} (${format.toUpperCase()}).`));
    }
  }

  const responses = responsesQuery.data ?? [];
  const proposal = proposalQuery.data;
  const sections = proposal?.sections ?? [];
  const selectedSection =
    sections.find((s) => s.section_key === activeSectionKey) ?? sections[0] ?? null;

  function currentDraftValue(item: BidResponseItem): string {
    return draftEdits[item.id] ?? item.draft_text ?? "";
  }

  return (
    <section className="panel workflow-form" aria-label="AI Bid Assistant">
      <div className="panel-header-row">
        <div>
          <p className="eyebrow">PHASE 6 · AI BID ASSISTANT</p>
          <h2>Bid Assistant &amp; Draft Proposal</h2>
          <p className="page-description">
            Generate evidence-grounded requirement responses and draft proposal sections.
            All drafts require human review and approval.
          </p>
        </div>
        <div className="form-actions">
          <button
            className="primary-button"
            type="button"
            disabled={generateDrafts.isPending}
            onClick={() => generateDrafts.mutate(undefined)}
          >
            {generateDrafts.isPending ? "Generating drafts…" : "Generate requirement drafts"}
          </button>
          <button
            className="secondary-button"
            type="button"
            disabled={generateProposal.isPending}
            onClick={() => generateProposal.mutate()}
          >
            {generateProposal.isPending ? "Assembling proposal…" : "Generate draft proposal"}
          </button>
        </div>
      </div>

      {error && <div className="form-message error" role="alert">{error}</div>}
      {success && <div className="form-message success" role="status">{success}</div>}

      <div className="form-actions" aria-label="Proposal exports">
        <button
          className="secondary-button"
          type="button"
          onClick={() => void handleExport("pdf", "proposal")}
        >
          Export PDF proposal
        </button>
        <button
          className="secondary-button"
          type="button"
          onClick={() => void handleExport("docx", "proposal")}
        >
          Export DOCX proposal
        </button>
        <button
          className="secondary-button"
          type="button"
          onClick={() => void handleExport("pdf", "responses")}
        >
          Export response summary
        </button>
        <button
          className="secondary-button"
          type="button"
          onClick={() => void handleExport("pdf", "evidence")}
        >
          Export evidence index
        </button>
      </div>

      <h3>Requirement Responses</h3>
      {responsesQuery.isPending && (
        <div className="empty-panel" role="status">Loading requirement responses…</div>
      )}
      {responsesQuery.isError && (
        <div className="form-message error" role="alert">
          {getApiErrorMessage(responsesQuery.error, "Could not load bid responses.")}
        </div>
      )}
      {!responsesQuery.isPending && !responsesQuery.isError && responses.length === 0 && (
        <div className="empty-panel">
          No bid responses generated yet. Click &ldquo;Generate requirement drafts&rdquo; to begin.
        </div>
      )}

      {responses.map((item) => (
        <article key={item.id} className="panel" aria-label={`Response for ${item.requirement_title}`}>
          <div className="panel-header-row">
            <div>
              <strong>{item.requirement_title}</strong>{" "}
              <span className="badge">{item.requirement_category}</span>{" "}
              <span className="badge">{item.review_status}</span>{" "}
              <span className="badge">{item.generation_status}</span>{" "}
              <span className="badge">
                {item.is_ai_generated
                  ? `AI: ${item.ai_model || item.ai_provider}`
                  : "Rule-based"}
              </span>
            </div>
            <button
              className="secondary-button"
              type="button"
              disabled={generateDrafts.isPending}
              onClick={() => generateDrafts.mutate([item.requirement_id])}
            >
              Regenerate draft
            </button>
          </div>
          <p className="page-description">{item.requirement_description}</p>

          {item.missing_information.length > 0 && (
            <div className="form-message error" role="status">
              <strong>Missing information / human input required:</strong>
              <ul>
                {item.missing_information.map((msg, idx) => (
                  <li key={idx}>{msg}</li>
                ))}
              </ul>
            </div>
          )}

          <label>
            Draft response
            <textarea
              aria-label={`Draft response for ${item.requirement_title}`}
              rows={5}
              value={currentDraftValue(item)}
              onChange={(event) =>
                setDraftEdits((prev) => ({ ...prev, [item.id]: event.target.value }))
              }
            />
          </label>

          <label>
            Reviewer notes
            <input
              aria-label={`Reviewer notes for ${item.requirement_title}`}
              type="text"
              value={noteEdits[item.id] ?? item.review_notes ?? ""}
              onChange={(event) =>
                setNoteEdits((prev) => ({ ...prev, [item.id]: event.target.value }))
              }
            />
          </label>

          <div className="form-actions">
            <button
              className="secondary-button"
              type="button"
              disabled={saveEdit.isPending}
              onClick={() =>
                saveEdit.mutate({
                  responseId: item.id,
                  draftText: currentDraftValue(item),
                  reviewNotes: noteEdits[item.id] ?? item.review_notes ?? undefined,
                })
              }
            >
              Save draft
            </button>
            <button
              className="primary-button"
              type="button"
              disabled={approve.isPending || !currentDraftValue(item).trim()}
              onClick={() =>
                approve.mutate({
                  responseId: item.id,
                  notes: noteEdits[item.id] ?? item.review_notes ?? undefined,
                })
              }
            >
              Approve response
            </button>
            <button
              className="secondary-button"
              type="button"
              disabled={reject.isPending}
              onClick={() =>
                reject.mutate({
                  responseId: item.id,
                  notes: noteEdits[item.id] ?? item.review_notes ?? undefined,
                })
              }
            >
              Reject response
            </button>
          </div>

          {item.evidence.length > 0 && (
            <div>
              <strong>Supporting Evidence Sources</strong>
              <ul>
                {item.evidence.map((ev) => (
                  <li key={ev.id}>
                    [{ev.source_kind}] {ev.document_name || "Organization profile"}
                    {ev.source_page ? ` (page ${ev.source_page})` : ""}
                    {ev.source_excerpt ? ` — "${ev.source_excerpt}"` : ""}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </article>
      ))}

      <h3>Proposal Sections (Draft)</h3>
      {proposalQuery.isPending && (
        <div className="empty-panel" role="status">Loading proposal sections…</div>
      )}
      {!proposalQuery.isPending && sections.length === 0 && (
        <div className="empty-panel">
          No proposal sections assembled yet. Click &ldquo;Generate draft proposal&rdquo; to build the structured draft.
        </div>
      )}
      {sections.length > 0 && (
        <div>
          <div className="form-actions" role="tablist" aria-label="Proposal sections">
            {sections.map((section) => (
              <button
                key={section.section_key}
                type="button"
                role="tab"
                aria-selected={selectedSection?.section_key === section.section_key}
                className={
                  selectedSection?.section_key === section.section_key
                    ? "primary-button"
                    : "secondary-button"
                }
                onClick={() => setActiveSectionKey(section.section_key)}
              >
                {section.sort_order}. {section.title} ({section.status})
              </button>
            ))}
          </div>

          {selectedSection && (
            <article className="panel" aria-label={`Proposal section ${selectedSection.title}`}>
              <div className="panel-header-row">
                <h4>
                  {selectedSection.sort_order}. {selectedSection.title}
                </h4>
                <span className="badge">{selectedSection.status}</span>
              </div>
              {selectedSection.content ? (
                <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit" }}>
                  {selectedSection.content}
                </pre>
              ) : (
                <p className="page-description">
                  Incomplete section — no verified company data available yet.
                </p>
              )}
              {selectedSection.missing_information.length > 0 && (
                <div className="form-message error" role="status">
                  <strong>Required user input:</strong>
                  <ul>
                    {selectedSection.missing_information.map((m, idx) => (
                      <li key={idx}>{m}</li>
                    ))}
                  </ul>
                </div>
              )}
            </article>
          )}
        </div>
      )}
    </section>
  );
}
