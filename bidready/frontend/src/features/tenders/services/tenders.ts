import { apiClient } from "../../../lib/api-client";

export type TenderStatus =
  | "draft"
  | "under_review"
  | "in_progress"
  | "ready"
  | "submitted"
  | "archived"
  | "active"
  | "awarded"
  | "lost";

export interface Tender {
  id: string;
  title: string;
  reference_number: string | null;
  issuing_authority: string | null;
  description: string | null;
  published_on: string | null;
  submission_deadline: string | null;
  estimated_budget: string | null;
  currency: string;
  source_url: string | null;
  status: TenderStatus;
  created_at: string;
  updated_at: string;
}

export interface TenderInput {
  title: string;
  reference_number?: string | null;
  issuing_authority?: string | null;
  description?: string | null;
  published_on?: string | null;
  submission_deadline?: string | null;
  estimated_budget?: string | null;
  currency?: string;
  source_url?: string | null;
  status?: TenderStatus;
}

export interface TenderFilters {
  q?: string;
  status?: TenderStatus | "";
  offset?: number;
  limit?: number;
}

export async function listTenders(filters: TenderFilters = {}): Promise<Tender[]> {
  const response = await apiClient.get<Tender[]>("/tenders", {
    params: {
      q: filters.q || undefined,
      status: filters.status || undefined,
      offset: filters.offset,
      limit: filters.limit,
    },
  });
  return response.data;
}

export async function listAllTenders(): Promise<Tender[]> {
  const pageSize = 100;
  const allTenders: Tender[] = [];
  for (let offset = 0; ; offset += pageSize) {
    const page = await listTenders({ offset, limit: pageSize });
    allTenders.push(...page);
    if (page.length < pageSize) return allTenders;
  }
}

export async function getTender(tenderId: string): Promise<Tender> {
  const response = await apiClient.get<Tender>(`/tenders/${tenderId}`);
  return response.data;
}

export async function createTender(input: TenderInput): Promise<Tender> {
  const response = await apiClient.post<Tender>("/tenders", input);
  return response.data;
}

export async function updateTender(
  tenderId: string,
  input: TenderInput,
): Promise<Tender> {
  const response = await apiClient.patch<Tender>(`/tenders/${tenderId}`, input);
  return response.data;
}

export async function deleteTender(tenderId: string): Promise<void> {
  await apiClient.delete(`/tenders/${tenderId}`);
}
