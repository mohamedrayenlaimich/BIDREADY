import { apiClient } from "../../../lib/api-client";

export type DocumentScope = "company" | "tender";

export type CompanyDocumentCategory =
  | "tax_certificate"
  | "company_registration"
  | "social_security"
  | "financial_statement"
  | "insurance"
  | "technical_certificate"
  | "other";

export interface BidReadyDocument {
  id: string;
  scope: DocumentScope;
  tender_id: string | null;
  name: string;
  media_type: string;
  category: string | null;
  description: string | null;
  issue_date: string | null;
  expiration_date: string | null;
  uploaded_at: string;
  expired: boolean;
}

export async function listDocuments(
  scope?: DocumentScope,
  tenderId?: string,
): Promise<BidReadyDocument[]> {
  const response = await apiClient.get<BidReadyDocument[]>("/documents", {
    params: { scope, tender_id: tenderId },
  });
  return response.data;
}

export async function uploadDocument(form: FormData): Promise<BidReadyDocument> {
  const response = await apiClient.post<BidReadyDocument>("/documents/upload", form);
  return response.data;
}

export async function downloadDocument(documentId: string): Promise<Blob> {
  const response = await apiClient.get<Blob>(`/documents/${documentId}/download`, {
    responseType: "blob",
  });
  return response.data;
}

export async function deleteDocument(documentId: string): Promise<void> {
  await apiClient.delete(`/documents/${documentId}`);
}
