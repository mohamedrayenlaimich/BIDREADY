import { apiClient } from "../../../lib/api-client";

export type GenerationStatus =
  | "COMPLETED"
  | "GENERATING"
  | "INSUFFICIENT_INFORMATION"
  | "MISSING_COMPANY_INFORMATION"
  | "NEEDS_HUMAN_INPUT"
  | "FAILED";

export type ReviewStatus =
  | "DRAFT"
  | "GENERATING"
  | "NEEDS_INPUT"
  | "NEEDS_REVIEW"
  | "APPROVED"
  | "REJECTED";

export type ProposalSectionStatus =
  | "POPULATED"
  | "INCOMPLETE"
  | "NEEDS_INPUT"
  | "NEEDS_REVIEW"
  | "APPROVED"
  | "REJECTED";

export interface ResponseEvidenceItem {
  id: string;
  company_document_id: string | null;
  evidence_match_id: string | null;
  source_kind: string;
  document_name: string | null;
  source_excerpt: string | null;
  source_page: number | null;
}

export interface BidResponseReviewItem {
  id: string;
  action: string;
  reviewer_id: string;
  notes: string | null;
  reviewed_at: string;
}

export interface BidResponseItem {
  id: string;
  tender_id: string;
  requirement_id: string;
  requirement_title: string;
  requirement_description: string;
  requirement_category: string;
  mandatory: boolean;
  draft_text: string | null;
  generation_status: GenerationStatus;
  review_status: ReviewStatus;
  missing_information: string[];
  ai_provider: string;
  ai_model: string | null;
  is_ai_generated: boolean;
  generated_by: string;
  generated_at: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  evidence: ResponseEvidenceItem[];
  reviews: BidResponseReviewItem[];
}

export interface ProposalSectionItem {
  id: string;
  tender_id: string;
  section_key: string;
  title: string;
  sort_order: number;
  content: string | null;
  status: ProposalSectionStatus;
  missing_information: string[];
  source_document_ids: string[];
  source_response_ids: string[];
  ai_provider: string;
  ai_model: string | null;
  is_ai_generated: boolean;
  generated_at: string;
}

export interface TenderProposal {
  tender_id: string;
  tender_title: string;
  is_draft: boolean;
  populated_sections: number;
  incomplete_sections: number;
  total_sections: number;
  sections: ProposalSectionItem[];
}

export type ExportFormat = "pdf" | "docx";
export type ExportKind = "proposal" | "responses" | "evidence";

export async function listBidResponses(tenderId: string): Promise<BidResponseItem[]> {
  const response = await apiClient.get<BidResponseItem[]>(`/tenders/${tenderId}/responses`);
  return response.data;
}

export async function generateBidResponses(
  tenderId: string,
  requirementIds?: string[],
): Promise<BidResponseItem[]> {
  const response = await apiClient.post<BidResponseItem[]>(
    `/tenders/${tenderId}/responses/generate`,
    requirementIds ? { requirement_ids: requirementIds } : undefined,
  );
  return response.data;
}

export async function updateBidResponse(
  responseId: string,
  payload: { draft_text?: string | null; review_notes?: string | null },
): Promise<BidResponseItem> {
  const response = await apiClient.patch<BidResponseItem>(`/responses/${responseId}`, payload);
  return response.data;
}

export async function approveBidResponse(
  responseId: string,
  notes?: string,
): Promise<BidResponseItem> {
  const response = await apiClient.post<BidResponseItem>(
    `/responses/${responseId}/approve`,
    notes ? { notes } : undefined,
  );
  return response.data;
}

export async function rejectBidResponse(
  responseId: string,
  notes?: string,
): Promise<BidResponseItem> {
  const response = await apiClient.post<BidResponseItem>(
    `/responses/${responseId}/reject`,
    notes ? { notes } : undefined,
  );
  return response.data;
}

export async function getTenderProposal(tenderId: string): Promise<TenderProposal> {
  const response = await apiClient.get<TenderProposal>(`/tenders/${tenderId}/proposal`);
  return response.data;
}

export async function generateTenderProposal(tenderId: string): Promise<TenderProposal> {
  const response = await apiClient.post<TenderProposal>(`/tenders/${tenderId}/proposal/generate`);
  return response.data;
}

export async function exportTenderProposal(
  tenderId: string,
  format: ExportFormat,
  kind: ExportKind,
): Promise<Blob> {
  const response = await apiClient.get<Blob>(`/tenders/${tenderId}/proposal/export`, {
    params: { format, kind },
    responseType: "blob",
  });
  return response.data;
}
