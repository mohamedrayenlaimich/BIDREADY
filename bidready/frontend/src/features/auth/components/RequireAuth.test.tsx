import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RequireAuth } from "./RequireAuth";

const authMocks = vi.hoisted(() => ({
  session: null as null | { user: { id: string } },
  signOut: vi.fn(),
  getCurrentUser: vi.fn(),
}));

vi.mock("../services/AuthProvider", () => ({
  useAuth: () => ({
    session: authMocks.session,
    isLoading: false,
    signOut: authMocks.signOut,
  }),
}));

vi.mock("../services/auth", () => ({
  getCurrentUser: authMocks.getCurrentUser,
}));

function renderProtectedRoute() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/private"]}>
        <Routes>
          <Route path="/login" element={<p>Login page</p>} />
          <Route element={<RequireAuth />}>
            <Route path="/private" element={<p>Private workspace</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("protected routes", () => {
  beforeEach(() => {
    authMocks.session = null;
    authMocks.signOut.mockResolvedValue(undefined);
  });

  it("redirects users without a session to login", async () => {
    renderProtectedRoute();
    expect(await screen.findByText("Login page")).toBeTruthy();
  });

  it("renders protected content after the backend verifies the profile", async () => {
    authMocks.session = { user: { id: "supabase-user-id" } };
    authMocks.getCurrentUser.mockResolvedValue({
      id: "supabase-user-id",
      email: "owner@example.test",
      full_name: "Workspace Owner",
    });

    renderProtectedRoute();

    expect(await screen.findByText("Private workspace")).toBeTruthy();
  });

  it("clears an expired session when the backend returns 401", async () => {
    authMocks.session = { user: { id: "supabase-user-id" } };
    authMocks.getCurrentUser.mockRejectedValue({
      isAxiosError: true,
      response: { status: 401 },
    });

    renderProtectedRoute();

    expect(await screen.findByText("Login page")).toBeTruthy();
    await waitFor(() => expect(authMocks.signOut).toHaveBeenCalledOnce());
  });
});
