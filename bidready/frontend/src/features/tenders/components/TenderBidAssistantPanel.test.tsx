import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TenderBidAssistantPanel } from "./TenderBidAssistantPanel";

const bidMocks = vi.hoisted(() => ({
  listBidResponses: vi.fn(),
  generateBidResponses: vi.fn(),
  updateBidResponse: vi.fn(),
  approveBidResponse: vi.fn(),
  rejectBidResponse: vi.fn(),
  getTenderProposal: vi.fn(),
  generateTenderProposal: vi.fn(),
  exportTenderProposal: vi.fn(),
}));

vi.mock("../services/bidAssistant", () => ({
  listBidResponses: bidMocks.listBidResponses,
  generateBidResponses: bidMocks.generateBidResponses,
  updateBidResponse: bidMocks.updateBidResponse,
  approveBidResponse: bidMocks.approveBidResponse,
  rejectBidResponse: bidMocks.rejectBidResponse,
  getTenderProposal: bidMocks.getTenderProposal,
  generateTenderProposal: bidMocks.generateTenderProposal,
  exportTenderProposal: bidMocks.exportTenderProposal,
}));

const groundedResponse = {
  id: "resp-1",
  tender_id: "tender-1",
  requirement_id: "req-1",
  requirement_title: "Valid tax certificate",
  requirement_description: "Provide a valid tax certificate.",
  requirement_category: "ADMINISTRATIVE",
  mandatory: true,
  draft_text: "Acme SME holds a valid tax certificate (tax-cert.pdf).",
  generation_status: "COMPLETED" as const,
  review_status: "NEEDS_REVIEW" as const,
  missing_information: [],
  ai_provider: "rules",
  ai_model: null,
  is_ai_generated: false,
  generated_by: "user-1",
  generated_at: "2026-12-14T00:00:00Z",
  reviewed_by: null,
  reviewed_at: null,
  review_notes: null,
  evidence: [
    {
      id: "ev-1",
      company_document_id: "doc-1",
      evidence_match_id: "match-1",
      source_kind: "accepted_evidence",
      document_name: "tax-cert.pdf",
      source_excerpt: "Valid tax certificate issued 2026.",
      source_page: 1,
    },
  ],
  reviews: [],
};

const missingInfoResponse = {
  ...groundedResponse,
  id: "resp-2",
  requirement_id: "req-2",
  requirement_title: "ISO 27001 Certification",
  requirement_category: "TECHNICAL",
  draft_text: null,
  generation_status: "INSUFFICIENT_INFORMATION" as const,
  review_status: "NEEDS_INPUT" as const,
  missing_information: ["No accepted evidence was found for ISO 27001 Certification."],
  evidence: [],
};

const proposalData = {
  tender_id: "tender-1",
  tender_title: "Cloud Modernization",
  is_draft: true,
  populated_sections: 1,
  incomplete_sections: 1,
  total_sections: 2,
  sections: [
    {
      id: "sec-1",
      tender_id: "tender-1",
      section_key: "executive_summary",
      title: "Executive Summary",
      sort_order: 1,
      content: "Draft summary content.",
      status: "POPULATED" as const,
      missing_information: [],
      source_document_ids: [],
      source_response_ids: ["resp-1"],
      ai_provider: "rules",
      ai_model: null,
      is_ai_generated: false,
      generated_at: "2026-12-14T00:00:00Z",
    },
    {
      id: "sec-2",
      tender_id: "tender-1",
      section_key: "technical_approach",
      title: "Technical Approach",
      sort_order: 4,
      content: null,
      status: "INCOMPLETE" as const,
      missing_information: ["Provide verified technical documentation."],
      source_document_ids: [],
      source_response_ids: [],
      ai_provider: "rules",
      ai_model: null,
      is_ai_generated: false,
      generated_at: "2026-12-14T00:00:00Z",
    },
  ],
};

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <TenderBidAssistantPanel tenderId="tender-1" />
    </QueryClientProvider>,
  );
}

describe("tender bid assistant panel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    bidMocks.listBidResponses.mockResolvedValue([groundedResponse, missingInfoResponse]);
    bidMocks.getTenderProposal.mockResolvedValue(proposalData);
    bidMocks.generateBidResponses.mockResolvedValue([groundedResponse, missingInfoResponse]);
    bidMocks.updateBidResponse.mockResolvedValue({ ...groundedResponse, draft_text: "Updated draft" });
    bidMocks.approveBidResponse.mockResolvedValue({ ...groundedResponse, review_status: "APPROVED" });
    bidMocks.rejectBidResponse.mockResolvedValue({ ...groundedResponse, review_status: "REJECTED" });
    bidMocks.generateTenderProposal.mockResolvedValue(proposalData);
    bidMocks.exportTenderProposal.mockResolvedValue(new Blob(["%PDF-1.4"], { type: "application/pdf" }));
  });

  it("renders evidence, missing info states, editing, approval, rejection, and export", async () => {
    renderPanel();

    expect(await screen.findByText("Valid tax certificate")).toBeTruthy();
    expect(screen.getByText(/tax-cert\.pdf \(page 1\)/)).toBeTruthy();
    expect(screen.getByText("INSUFFICIENT_INFORMATION")).toBeTruthy();
    expect(screen.getByText(/No accepted evidence was found for ISO 27001 Certification/)).toBeTruthy();

    // Generate drafts
    fireEvent.click(screen.getByRole("button", { name: "Generate requirement drafts" }));
    await waitFor(() => expect(bidMocks.generateBidResponses).toHaveBeenCalledWith("tender-1", undefined));

    // Edit and save draft
    const textarea = screen.getByLabelText("Draft response for Valid tax certificate");
    fireEvent.change(textarea, { target: { value: "Updated draft" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0]);
    await waitFor(() =>
      expect(bidMocks.updateBidResponse).toHaveBeenCalledWith("resp-1", {
        draft_text: "Updated draft",
        review_notes: undefined,
      }),
    );

    // Approve & reject
    fireEvent.click(screen.getAllByRole("button", { name: "Approve response" })[0]);
    await waitFor(() => expect(bidMocks.approveBidResponse).toHaveBeenCalledWith("resp-1", undefined));

    fireEvent.click(screen.getAllByRole("button", { name: "Reject response" })[0]);
    await waitFor(() => expect(bidMocks.rejectBidResponse).toHaveBeenCalledWith("resp-1", undefined));

    // Proposal section navigation
    fireEvent.click(screen.getByRole("tab", { name: /Technical Approach/i }));
    expect(await screen.findByText(/Provide verified technical documentation/)).toBeTruthy();

    // Export
    const createObjectUrl = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:mock");
    const revokeObjectUrl = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    fireEvent.click(screen.getByRole("button", { name: "Export PDF proposal" }));
    await waitFor(() => expect(bidMocks.exportTenderProposal).toHaveBeenCalledWith("tender-1", "pdf", "proposal"));
    createObjectUrl.mockRestore();
    revokeObjectUrl.mockRestore();
  });
});
