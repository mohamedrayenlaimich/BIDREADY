import axios from "axios";
import { getAccessToken, refreshAccessToken } from "./auth-token";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export const apiClient = axios.create({
  baseURL: apiBaseUrl,
  timeout: 10_000,
  headers: {
    Accept: "application/json",
  },
});

export function getApiErrorStatus(error: unknown): number | undefined {
  return axios.isAxiosError(error) ? error.response?.status : undefined;
}

export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    const detail: unknown = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (!error.response) return "Could not connect to BidReady. Check the API connection and try again.";
  }
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

apiClient.interceptors.request.use(async (request) => {
  const accessToken = await getAccessToken();
  if (accessToken) request.headers.Authorization = `Bearer ${accessToken}`;
  else delete request.headers.Authorization;
  return request;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!axios.isAxiosError(error) || error.response?.status !== 401 || !error.config) {
      throw error;
    }

    const request = error.config as typeof error.config & { authRefreshRetried?: boolean };
    const authorization = request.headers.get("Authorization");
    if (!authorization || request.authRefreshRetried) throw error;

    request.authRefreshRetried = true;
    let refreshedToken: string | null;
    try {
      refreshedToken = await refreshAccessToken();
    } catch {
      console.warn("Supabase token refresh failed after an API 401 response.");
      throw error;
    }

    if (!refreshedToken || authorization === `Bearer ${refreshedToken}`) throw error;
    request.headers.set("Authorization", `Bearer ${refreshedToken}`);
    return apiClient.request(request);
  },
);

export interface HealthResponse {
  status: "healthy";
  application: "BidReady";
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>("/health");
  return response.data;
}
