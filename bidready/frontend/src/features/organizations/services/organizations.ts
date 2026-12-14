import { apiClient } from "../../../lib/api-client";

export interface OrganizationMember {
  user_id: string;
  email: string | null;
  full_name: string | null;
  role: "owner" | "admin" | "member" | "viewer";
}

export interface Organization {
  id: string;
  name: string;
  legal_identifier: string | null;
  industry: string | null;
  address: string | null;
  contact_email: string | null;
  phone_number: string | null;
  created_by_user_id: string;
  created_at: string;
  updated_at: string;
  role: OrganizationMember["role"];
  members: OrganizationMember[];
}

export interface OrganizationCreateInput {
  name: string;
  legal_identifier: string;
  industry: string;
  address: string;
  contact_email: string;
  phone_number: string;
}

export async function getCurrentOrganization(): Promise<Organization> {
  const response = await apiClient.get<Organization>("/organizations/current");
  return response.data;
}

export async function createOrganization(
  company: OrganizationCreateInput,
): Promise<Organization> {
  const response = await apiClient.post<Organization>("/organizations", company);
  return response.data;
}
