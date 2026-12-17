import { apiClient } from "../../../lib/api-client";

export type AnalysisStatus = "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";
export type RequirementCategory =
  | "ADMINISTRATIVE"
  | "TECHNICAL"
  | "FINANCIAL"
  | "ELIGIBILITY"
  | "LEGAL"
  | "SUBMISSION"
  | "EVALUATION";
export type RequirementReviewStatus = "NEEDS_REVIEW" | "VERIFIED" | "REJECTED";
export type ObligationType =
  | "mandatory"
  | "conditional"
  | "optional"
  | "evaluation"
  | "contractual";
export type EvidenceQuality = "exact" | "reconstructed" | "ocr" | "incomplete";

export interface ExtractionJob {
  id: string;
  analysis_id: string;
  status: AnalysisStatus;
  attempts: number;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface TenderAnalysis {
  id: string;
  tender_id: string;
  status: AnalysisStatus;
  provider: string;
  error_message: string | null;
  job_id: string | null;
  requirement_count: number;
  warnings: string[];
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface RequirementEvidence {
  id: string;
  source_document_id: string;
  document_name: string;
  page_number: number | null;
  section_heading: string | null;
  evidence_excerpt: string;
}

export interface TenderRequirement {
  id: string;
  title: string;
  description: string;
  category: RequirementCategory;
  mandatory: boolean;
  requirement_code?: string | null;
  obligation_type?: ObligationType;
  condition_text?: string | null;
  confidence: number | null;
  extraction_confidence?: number | null;
  classification_confidence?: number | null;
  evidence_quality?: EvidenceQuality | null;
  actor?: string | null;
  lifecycle_stage?: string | null;
  clause_type?: string | null;
  warnings?: string[];
  review_status: RequirementReviewStatus;
  evidence: RequirementEvidence[];
  created_at: string;
  updated_at: string;
}

export interface RequirementUpdate {
  title?: string;
  description?: string;
  category?: RequirementCategory;
  mandatory?: boolean;
}

export async function startAnalysis(tenderId: string): Promise<ExtractionJob> {
  const response = await apiClient.post<ExtractionJob>(`/tenders/${tenderId}/analyze`);
  return response.data;
}

export async function getAnalysis(tenderId: string): Promise<TenderAnalysis> {
  const response = await apiClient.get<TenderAnalysis>(`/tenders/${tenderId}/analysis`);
  return response.data;
}

export async function listRequirements(tenderId: string): Promise<TenderRequirement[]> {
  const response = await apiClient.get<TenderRequirement[]>(
    `/tenders/${tenderId}/requirements`,
  );
  return response.data;
}

export async function updateRequirement(
  requirementId: string,
  updates: RequirementUpdate,
): Promise<TenderRequirement> {
  const response = await apiClient.patch<TenderRequirement>(
    `/requirements/${requirementId}`,
    updates,
  );
  return response.data;
}

export async function setRequirementReview(
  requirementId: string,
  action: "validate" | "reject" | "needs-review",
): Promise<TenderRequirement> {
  const response = await apiClient.post<TenderRequirement>(
    `/requirements/${requirementId}/${action}`,
  );
  return response.data;
}
