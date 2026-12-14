import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TenderCompliancePanel } from "./TenderCompliancePanel";

const complianceMocks = vi.hoisted(() => ({
  listDocuments: vi.fn(),
  getCompliance: vi.fn(),
  checkCompliance: vi.fn(),
  reviewCompliance: vi.fn(),
  associateEvidence: vi.fn(),
  downloadComplianceReport: vi.fn(),
}));

vi.mock("../../documents/services/documents", () => ({
  listDocuments: complianceMocks.listDocuments,
}));

vi.mock("../services/compliance", () => ({
  getCompliance: complianceMocks.getCompliance,
  checkCompliance: complianceMocks.checkCompliance,
  reviewCompliance: complianceMocks.reviewCompliance,
  associateEvidence: complianceMocks.associateEvidence,
  downloadComplianceReport: complianceMocks.downloadComplianceReport,
}));

const match = {
  id: "match-1",
  document_id: "company-doc-1",
  document_name: "tax-certificate.pdf",
  category: "tax_certificate",
  score: 0.87,
  explanation: "The extracted text shares the tax certificate terms.",
  source_excerpt: "The bidder must provide a valid tax certificate.",
  page_number: 1,
  expiration_date: null,
  evidence_status: "CURRENT",
  status: "suggested" as const,
};

const assessment = {
  id: "assessment-1",
  tender_id: "tender-1",
  status: "COMPLETED" as const,
  generated_at: "2026-01-01T00:00:00Z",
  warnings: [],
  summary: {
    total_requirements: 1,
    satisfied: 0,
    missing: 0,
    expired: 0,
    needs_review: 1,
    not_applicable: 0,
    progress_percent: 0,
  },
  items: [{
    id: "item-1",
    requirement_id: "requirement-1",
    title: "Valid tax certificate",
    description: "The bidder must provide a valid tax certificate.",
    category: "ADMINISTRATIVE",
    mandatory: true,
    status: "NEEDS_REVIEW" as const,
    explanation: "Potential evidence matches were found; a reviewer must assess relevance and validity.",
    notes: null,
    tender_evidence: [{
      id: "source-1",
      source_document_id: "tender-doc-1",
      document_name: "notice.pdf",
      page_number: 4,
      section_heading: "Administrative documents",
      evidence_excerpt: "The bidder must provide a valid tax certificate.",
    }],
    matches: [match],
    reviews: [],
  }],
};

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <TenderCompliancePanel tenderId="tender-1" />
    </QueryClientProvider>,
  );
}

describe("tender compliance panel", () => {
  beforeEach(() => {
    complianceMocks.getCompliance.mockResolvedValue(assessment);
    complianceMocks.listDocuments.mockResolvedValue([{
      id: "company-doc-1",
      scope: "company",
      tender_id: null,
      name: "tax-certificate.pdf",
      media_type: "application/pdf",
      category: "tax_certificate",
      description: null,
      issue_date: null,
      expiration_date: null,
      uploaded_at: "2026-01-01T00:00:00Z",
      expired: false,
    }]);
    complianceMocks.checkCompliance.mockResolvedValue(assessment);
    complianceMocks.reviewCompliance.mockResolvedValue(assessment.items[0]);
    complianceMocks.associateEvidence.mockResolvedValue([match]);
    complianceMocks.downloadComplianceReport.mockResolvedValue(new Blob(["report"]));
  });

  it("shows status counts, requirement evidence, and filters by status", async () => {
    renderPanel();
    expect(await screen.findByText("Valid tax certificate")).toBeTruthy();
    expect(screen.getAllByText("The bidder must provide a valid tax certificate.")).toHaveLength(3);
    expect(screen.getByText("87% match score")).toBeTruthy();

    fireEvent.change(screen.getByRole("combobox", { name: "Filter by compliance status" }), {
      target: { value: "MISSING" },
    });
    expect(screen.getByText("No requirements match these filters")).toBeTruthy();
    expect(screen.queryByText("87% match score")).toBeNull();
  });

  it("requires a human review action before accepting a suggested match", async () => {
    renderPanel();
    await screen.findByText("Valid tax certificate");
    fireEvent.click(screen.getByRole("button", { name: "Accept evidence" }));

    await waitFor(() => {
      expect(complianceMocks.reviewCompliance).toHaveBeenCalledWith(
        "assessment-1",
        {
          requirement_id: "requirement-1",
          decision: "ACCEPT_MATCH",
          match_id: "match-1",
        },
      );
    });
  });

  it("requires a reason before marking a requirement not applicable", async () => {
    renderPanel();
    await screen.findByText("Valid tax certificate");
    const notApplicable = screen.getByRole("button", { name: "Mark not applicable" });
    expect(notApplicable).toHaveProperty("disabled", true);
    fireEvent.change(screen.getByLabelText("Reviewer reason or note"), {
      target: { value: "Company is exempt under the tender conditions." },
    });
    expect(notApplicable).toHaveProperty("disabled", false);
    fireEvent.click(notApplicable);

    await waitFor(() => {
      expect(complianceMocks.reviewCompliance).toHaveBeenCalledWith(
        "assessment-1",
        expect.objectContaining({
          decision: "NOT_APPLICABLE",
          reason: "Company is exempt under the tender conditions.",
        }),
      );
    });
  });
});
