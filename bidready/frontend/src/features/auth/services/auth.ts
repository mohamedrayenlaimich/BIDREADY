import { apiClient } from "../../../lib/api-client";

export interface UserProfile {
  id: string;
  email: string | null;
  full_name: string | null;
}

export async function getCurrentUser(): Promise<UserProfile> {
  const response = await apiClient.get<UserProfile>("/auth/me");
  return response.data;
}
