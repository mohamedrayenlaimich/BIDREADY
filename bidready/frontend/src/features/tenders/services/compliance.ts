import { apiClient } from "../../../lib/api-client";
import type { RequirementEvidence } from "./analysis";

export type ComplianceStatus =
  | "SATISFIED"
  | "MISSING"
  | "EXPIRED"
  | "NEEDS_REVIEW"
  | "NOT_APPLICABLE";

export type EvidenceMatchStatus = "suggested" | "accepted" | "rejected";
export type ComplianceReviewDecision =
  | "ACCEPT_MATCH"
  | "REJECT_MATCH"
  | "MARK_MISSING"
  | "CONFIRM_EXPIRED"
  | "NOT_APPLICABLE"
  | "ADD_NOTE";

export interface ComplianceEvidenceMatch {
  id: string;
  document_id: string;
  document_name: string;
  category: string | null;
  score: number;
  explanation: string;
  source_excerpt: string | null;
  page_number: number | null;
  expiration_date: string | null;
  evidence_status: string;
  status: EvidenceMatchStatus;
}

export interface ComplianceReview {
  id: string;
  decision: string;
  reviewer_id: string;
  reason: string | null;
  notes: string | null;
  reviewed_at: string;
}

export interface RequirementCompliance {
  id: string;
  requirement_id: string;
  title: string;
  description: string;
  category: string;
  mandatory: boolean;
  status: ComplianceStatus;
  explanation: string;
  notes: string | null;
  tender_evidence: RequirementEvidence[];
  matches: ComplianceEvidenceMatch[];
  reviews: ComplianceReview[];
}

export interface ComplianceAssessment {
  id: string;
  tender_id: string;
  status: "COMPLETED" | "FAILED";
  generated_at: string;
  warnings: string[];
  summary: {
    total_requirements: number;
    satisfied: number;
    missing: number;
    expired: number;
    needs_review: number;
    not_applicable: number;
    progress_percent: number;
  };
  items: RequirementCompliance[];
}

export interface ComplianceReviewUpdate {
  requirement_id: string;
  decision: ComplianceReviewDecision;
  match_id?: string;
  reason?: string;
  notes?: string;
}

export async function getCompliance(tenderId: string): Promise<ComplianceAssessment> {
  const response = await apiClient.get<ComplianceAssessment>(
    `/tenders/${tenderId}/compliance`,
  );
  return response.data;
}

export async function checkCompliance(tenderId: string): Promise<ComplianceAssessment> {
  const response = await apiClient.post<ComplianceAssessment>(
    `/tenders/${tenderId}/compliance/check`,
    undefined,
    { timeout: 120_000 },
  );
  return response.data;
}

export async function reviewCompliance(
  assessmentId: string,
  update: ComplianceReviewUpdate,
): Promise<RequirementCompliance> {
  const response = await apiClient.patch<RequirementCompliance>(
    `/compliance/${assessmentId}/review`,
    update,
  );
  return response.data;
}

export async function associateEvidence(
  requirementId: string,
  companyDocumentId: string,
): Promise<ComplianceEvidenceMatch[]> {
  const response = await apiClient.post<ComplianceEvidenceMatch[]>(
    `/requirements/${requirementId}/evidence`,
    { company_document_id: companyDocumentId },
  );
  return response.data;
}

export async function downloadComplianceReport(tenderId: string): Promise<Blob> {
  const response = await apiClient.get<Blob>(
    `/tenders/${tenderId}/compliance/report`,
    { responseType: "blob" },
  );
  return response.data;
}
