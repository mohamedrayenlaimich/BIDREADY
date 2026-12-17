import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TenderAnalysisPanel } from "./TenderAnalysisPanel";

const analysisMocks = vi.hoisted(() => ({
  listDocuments: vi.fn(),
  downloadDocument: vi.fn(),
  getAnalysis: vi.fn(),
  listRequirements: vi.fn(),
  startAnalysis: vi.fn(),
  updateRequirement: vi.fn(),
  setRequirementReview: vi.fn(),
}));

vi.mock("../../documents/services/documents", () => ({
  listDocuments: analysisMocks.listDocuments,
  downloadDocument: analysisMocks.downloadDocument,
}));

vi.mock("../services/analysis", () => ({
  getAnalysis: analysisMocks.getAnalysis,
  listRequirements: analysisMocks.listRequirements,
  startAnalysis: analysisMocks.startAnalysis,
  updateRequirement: analysisMocks.updateRequirement,
  setRequirementReview: analysisMocks.setRequirementReview,
}));

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <TenderAnalysisPanel tenderId="tender-1" />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const document = {
  id: "doc-1",
  scope: "tender" as const,
  tender_id: "tender-1",
  name: "notice.pdf",
  media_type: "application/pdf",
  category: null,
  description: null,
  issue_date: null,
  expiration_date: null,
  uploaded_at: "2026-01-01T00:00:00Z",
  expired: false,
};

const completedAnalysis = {
  id: "analysis-1",
  tender_id: "tender-1",
  status: "COMPLETED" as const,
  provider: "rules",
  error_message: null,
  job_id: "job-1",
  requirement_count: 2,
  warnings: [],
  created_at: "2026-01-01T00:00:00Z",
  started_at: "2026-01-01T00:00:00Z",
  completed_at: "2026-01-01T00:01:00Z",
};

const requirements = [
  {
    id: "requirement-1",
    title: "Submit a tax certificate",
    description: "The bidder must submit a valid tax certificate.",
    category: "ADMINISTRATIVE" as const,
    mandatory: true,
    confidence: 0.88,
    review_status: "NEEDS_REVIEW" as const,
    evidence: [{
      id: "evidence-1",
      source_document_id: "doc-1",
      document_name: "notice.pdf",
      page_number: 4,
      section_heading: "Administrative documents",
      evidence_excerpt: "The bidder must submit a valid tax certificate.",
    }],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "requirement-2",
    title: "Maintain the offer for 90 days",
    description: "The offer shall remain valid for 90 days.",
    category: "SUBMISSION" as const,
    mandatory: true,
    confidence: 0.9,
    review_status: "NEEDS_REVIEW" as const,
    evidence: [],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

describe("tender analysis panel", () => {
  beforeEach(() => {
    analysisMocks.listDocuments.mockResolvedValue([document]);
    analysisMocks.getAnalysis.mockResolvedValue(completedAnalysis);
    analysisMocks.listRequirements.mockResolvedValue(requirements);
    analysisMocks.startAnalysis.mockResolvedValue({
      id: "job-1",
      analysis_id: "analysis-1",
      status: "PENDING",
      attempts: 0,
      error_code: null,
      error_message: null,
      created_at: "2026-01-01T00:00:00Z",
      started_at: null,
      completed_at: null,
    });
    analysisMocks.setRequirementReview.mockResolvedValue({
      ...requirements[0],
      review_status: "VERIFIED",
    });
    analysisMocks.updateRequirement.mockResolvedValue(requirements[0]);
  });

  it("shows analysis status, filters by category, and exposes quoted evidence", async () => {
    renderPanel();
    expect(await screen.findByText("Completed")).toBeTruthy();
    expect(await screen.findAllByText("The bidder must submit a valid tax certificate.")).toHaveLength(2);
    expect(await screen.findByText("Submit a tax certificate")).toBeTruthy();
    expect(screen.getByText("Source evidence · notice.pdf · page 4")).toBeTruthy();

    fireEvent.change(screen.getByRole("combobox", { name: "Filter by requirement category" }), {
      target: { value: "SUBMISSION" },
    });
    expect(screen.getByText("Maintain the offer for 90 days")).toBeTruthy();
    expect(screen.queryByText("Submit a tax certificate")).toBeNull();
  });

  it("permits a reviewer to confirm extracted evidence", async () => {
    renderPanel();
    await screen.findByText("Completed");
    await screen.findByText("Submit a tax certificate");
    fireEvent.click(screen.getAllByRole("button", { name: "Confirm evidence" })[0]!);

    await waitFor(() => {
      expect(analysisMocks.setRequirementReview).toHaveBeenCalledWith(
        "requirement-1",
        "validate",
      );
    });
    expect(await screen.findByRole("status")).toBeTruthy();
  });

  it("queues a new analysis when there is no previous analysis", async () => {
    analysisMocks.getAnalysis
      .mockRejectedValueOnce({
        isAxiosError: true,
        response: { status: 404 },
      })
      .mockResolvedValue({
        ...completedAnalysis,
        status: "PENDING",
        requirement_count: 0,
      });
    renderPanel();
    await screen.findByText("No analysis has been run for this tender.");
    fireEvent.click(screen.getByRole("button", { name: "Start analysis" }));

    await waitFor(() => {
      expect(analysisMocks.startAnalysis).toHaveBeenCalledWith("tender-1");
    });
    expect(await screen.findByText("Queued")).toBeTruthy();
  });

  it("shows qualitative confidence, actor context, and review warnings", async () => {
    analysisMocks.listRequirements.mockResolvedValue([
      {
        ...requirements[0],
        actor: "bidder",
        lifecycle_stage: "submission",
        evidence_quality: "exact",
        extraction_confidence: 0.9,
        classification_confidence: 0.86,
        warnings: ["Conditional requirement; confirm whether it applies."],
      },
      requirements[1],
    ]);
    renderPanel();
    await screen.findByText("Submit a tax certificate");
    expect(screen.getByText("Evidence: exact quote")).toBeTruthy();
    expect(screen.getAllByText("High confidence")).toHaveLength(2);
    expect(screen.getByText("Bidder · Submission")).toBeTruthy();
    expect(screen.getByText("Conditional requirement; confirm whether it applies.")).toBeTruthy();
    expect(screen.queryByText(/% confidence/)).toBeNull();
  });

  it("saves reviewer edits", async () => {
    renderPanel();
    await screen.findByText("Completed");
    await screen.findByText("Submit a tax certificate");
    fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[0]!);
    fireEvent.change(screen.getByLabelText("Title"), {
      target: { value: "Tax certificate, current" },
    });
    fireEvent.submit(screen.getByRole("button", { name: "Save edits" }).closest("form")!);

    await waitFor(() => {
      expect(analysisMocks.updateRequirement.mock.calls[0]?.[0]).toBe("requirement-1");
      expect(analysisMocks.updateRequirement.mock.calls[0]?.[1]).toEqual({
        title: "Tax certificate, current",
        description: "The bidder must submit a valid tax certificate.",
        category: "ADMINISTRATIVE",
        mandatory: true,
      });
    });
  });
});
