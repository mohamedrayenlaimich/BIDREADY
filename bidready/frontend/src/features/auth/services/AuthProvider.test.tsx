import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AxiosError, type InternalAxiosRequestConfig } from "axios";
import type { Session, SupabaseClient } from "@supabase/supabase-js";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "../../../lib/api-client";
import { getAccessToken } from "../../../lib/auth-token";
import { getSupabaseClient } from "../../../lib/supabase";
import { AuthProvider, useAuth } from "./AuthProvider";

const supabaseMocks = vi.hoisted(() => ({
  auth: {
    onAuthStateChange: vi.fn(),
    getSession: vi.fn(),
    signInWithPassword: vi.fn(),
    signUp: vi.fn(),
    signOut: vi.fn(),
    refreshSession: vi.fn(),
  },
  getSupabaseClient: vi.fn(),
}));

vi.mock("../../../lib/supabase", () => ({
  getSupabaseClient: supabaseMocks.getSupabaseClient,
  isSupabaseConfigured: true,
}));

function createSession(accessToken: string): Session {
  return {
    access_token: accessToken,
    token_type: "bearer",
    expires_in: 3600,
    expires_at: 4_000_000_000,
    refresh_token: "refresh-token",
    user: {
      id: "supabase-user-id",
      app_metadata: { provider: "email", providers: ["email"] },
      user_metadata: { full_name: "BidReady User" },
      aud: "authenticated",
      created_at: "2026-01-01T00:00:00.000Z",
      email: "user@example.test",
    },
  } as Session;
}

function AuthProbe() {
  const { session, signIn, signUp, signOut } = useAuth();
  return (
    <div>
      <p>{session?.user.email ?? "signed out"}</p>
      <button onClick={() => void signIn("user@example.test", "password123")}>
        Sign in through provider
      </button>
      <button onClick={() => void signUp("new@example.test", "password123", "New User")}>
        Register through provider
      </button>
      <button onClick={() => void signOut()}>Sign out through provider</button>
    </div>
  );
}

describe("AuthProvider", () => {
  beforeEach(() => {
    const client = { auth: supabaseMocks.auth } as unknown as SupabaseClient;
    vi.mocked(getSupabaseClient).mockResolvedValue(client);
    supabaseMocks.auth.onAuthStateChange.mockReturnValue({
      data: { subscription: { unsubscribe: vi.fn() } },
    });
    supabaseMocks.auth.getSession.mockResolvedValue({
      data: { session: createSession("restored-token") },
      error: null,
    });
    supabaseMocks.auth.signInWithPassword.mockResolvedValue({
      data: { session: createSession("signed-in-token") },
      error: null,
    });
    supabaseMocks.auth.signUp.mockResolvedValue({
      data: { session: createSession("registered-token") },
      error: null,
    });
    supabaseMocks.auth.signOut.mockResolvedValue({ error: null });
    supabaseMocks.auth.refreshSession.mockResolvedValue({
      data: { session: createSession("refreshed-token") },
      error: null,
    });
  });

  it("restores a persisted session and attaches its bearer token to API requests", async () => {
    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
    );

    expect(await screen.findByText("user@example.test")).toBeTruthy();
    expect(await getAccessToken()).toBe("restored-token");
    const response = await apiClient.get("/test-token", {
      adapter: async (config) => ({
        data: {},
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      }),
    });
    expect(response.config.headers.Authorization).toBe("Bearer restored-token");
  });

  it("updates and clears the backend token through login and logout", async () => {
    supabaseMocks.auth.getSession
      .mockResolvedValueOnce({ data: { session: null }, error: null })
      .mockResolvedValue({ data: { session: createSession("signed-in-token") }, error: null });
    supabaseMocks.auth.signOut.mockImplementation(async () => {
      supabaseMocks.auth.getSession.mockResolvedValue({
        data: { session: null },
        error: null,
      });
      return { error: null };
    });
    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
    );

    await waitFor(() => expect(screen.getByText("signed out")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Sign in through provider" }));
    await waitFor(() => {
      expect(supabaseMocks.auth.signInWithPassword).toHaveBeenCalledWith({
        email: "user@example.test",
        password: "password123",
      });
    });
    const authenticatedResponse = await apiClient.get("/after-sign-in", {
      adapter: async (config) => ({
        data: {},
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      }),
    });
    expect(authenticatedResponse.config.headers.Authorization).toBe("Bearer signed-in-token");

    fireEvent.click(screen.getByRole("button", { name: "Sign out through provider" }));
    await waitFor(() => expect(screen.getByText("signed out")).toBeTruthy());
    const signedOutResponse = await apiClient.get("/after-sign-out", {
      adapter: async (config) => ({
        data: {},
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      }),
    });
    expect(signedOutResponse.config.headers.Authorization).toBeUndefined();
  });

  it("passes the user's name to Supabase registration and stores the returned token", async () => {
    supabaseMocks.auth.getSession
      .mockResolvedValueOnce({ data: { session: null }, error: null })
      .mockResolvedValue({ data: { session: createSession("registered-token") }, error: null });
    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
    );

    await waitFor(() => expect(screen.getByText("signed out")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Register through provider" }));

    await waitFor(() => {
      expect(supabaseMocks.auth.signUp).toHaveBeenCalledWith({
        email: "new@example.test",
        password: "password123",
        options: { data: { full_name: "New User" } },
      });
    });
    const response = await apiClient.get("/after-registration", {
      adapter: async (config) => ({
        data: {},
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      }),
    });
    expect(response.config.headers.Authorization).toBe("Bearer registered-token");
  });

  it("holds API requests until persisted-session restoration completes", async () => {
    let resolveInitialSession!: (result: {
      data: { session: Session };
      error: null;
    }) => void;
    supabaseMocks.auth.getSession
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveInitialSession = resolve;
          }),
      )
      .mockResolvedValue({
        data: { session: createSession("restored-after-wait") },
        error: null,
      });

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
    );

    const adapter = vi.fn(async (config: InternalAxiosRequestConfig) => ({
      data: {},
      status: 200,
      statusText: "OK",
      headers: {},
      config,
    }));
    const request = apiClient.get("/wait-for-session", { adapter });
    await act(async () => Promise.resolve());
    expect(adapter).not.toHaveBeenCalled();

    await act(async () => {
      resolveInitialSession({
        data: { session: createSession("restored-after-wait") },
        error: null,
      });
      await request;
    });

    expect(adapter).toHaveBeenCalledOnce();
    expect(adapter.mock.calls[0]?.[0].headers.Authorization).toBe(
      "Bearer restored-after-wait",
    );
  });

  it("keeps a newer auth-state event when initial session restoration resolves late", async () => {
    let resolveInitialSession!: (result: {
      data: { session: Session };
      error: null;
    }) => void;
    supabaseMocks.auth.getSession.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveInitialSession = resolve;
        }),
    );

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
    );
    await waitFor(() => expect(supabaseMocks.auth.onAuthStateChange).toHaveBeenCalledOnce());

    const authStateCallback = supabaseMocks.auth.onAuthStateChange.mock.calls[0]?.[0] as (
      event: string,
      session: Session | null,
    ) => void;
    const newerSession = createSession("newer-auth-event-token");
    newerSession.user.email = "newer@example.test";
    supabaseMocks.auth.getSession.mockResolvedValue({
      data: { session: newerSession },
      error: null,
    });
    act(() => authStateCallback("SIGNED_IN", newerSession));

    await act(async () => {
      resolveInitialSession({
        data: { session: createSession("stale-restored-token") },
        error: null,
      });
    });

    expect(await screen.findByText("newer@example.test")).toBeTruthy();
    const response = await apiClient.get("/after-auth-state-race", {
      adapter: async (config) => ({
        data: {},
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      }),
    });
    expect(response.config.headers.Authorization).toBe("Bearer newer-auth-event-token");
  });

  it("shares the latest session lookup across concurrent API requests", async () => {
    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
    );
    await screen.findByText("user@example.test");
    supabaseMocks.auth.getSession.mockClear();

    const adapter = vi.fn(async (config: InternalAxiosRequestConfig) => ({
      data: {},
      status: 200,
      statusText: "OK",
      headers: {},
      config,
    }));
    await Promise.all([
      apiClient.get("/concurrent-one", { adapter }),
      apiClient.get("/concurrent-two", { adapter }),
    ]);

    expect(supabaseMocks.auth.getSession).toHaveBeenCalledOnce();
    expect(adapter).toHaveBeenCalledTimes(2);
    expect(adapter.mock.calls.map(([config]) => config.headers.Authorization)).toEqual([
      "Bearer restored-token",
      "Bearer restored-token",
    ]);
  });

  it("refreshes a session near expiry before sending the API request", async () => {
    const expiredSoon = {
      ...createSession("expiring-token"),
      expires_at: Math.floor(Date.now() / 1000) + 1,
    };
    supabaseMocks.auth.getSession.mockResolvedValue({
      data: { session: expiredSoon },
      error: null,
    });
    supabaseMocks.auth.refreshSession.mockResolvedValue({
      data: { session: createSession("refreshed-token") },
      error: null,
    });

    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
    );
    await screen.findByText("user@example.test");

    const response = await apiClient.get("/refresh-before-request", {
      adapter: async (config) => ({
        data: {},
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      }),
    });

    expect(supabaseMocks.auth.refreshSession).toHaveBeenCalledOnce();
    expect(response.config.headers.Authorization).toBe("Bearer refreshed-token");
  });

  it("does not attach a bearer header when Supabase has no session", async () => {
    supabaseMocks.auth.getSession.mockResolvedValue({
      data: { session: null },
      error: null,
    });
    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
    );
    await screen.findByText("signed out");

    const response = await apiClient.get("/without-session", {
      adapter: async (config) => ({
        data: {},
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      }),
    });

    expect(response.config.headers.Authorization).toBeUndefined();
  });

  it("refreshes once and retries concurrent requests rejected with 401", async () => {
    let currentSession = createSession("old-access-token");
    supabaseMocks.auth.getSession.mockImplementation(async () => ({
      data: { session: currentSession },
      error: null,
    }));
    supabaseMocks.auth.refreshSession.mockImplementation(async () => {
      currentSession = createSession("new-access-token");
      return { data: { session: currentSession }, error: null };
    });
    render(
      <AuthProvider>
        <AuthProbe />
      </AuthProvider>,
    );
    await screen.findByText("user@example.test");

    const attempts = new Map<string, number>();
    const adapter = async (config: InternalAxiosRequestConfig) => {
      const path = config.url ?? "";
      const attempt = (attempts.get(path) ?? 0) + 1;
      attempts.set(path, attempt);
      if (attempt === 1) {
        const response = {
          data: { detail: "Unauthorized" },
          status: 401,
          statusText: "Unauthorized",
          headers: {},
          config,
        };
        throw new AxiosError(
          "Unauthorized",
          "ERR_BAD_REQUEST",
          config,
          undefined,
          response,
        );
      }
      return {
        data: {},
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      };
    };

    const [first, second] = await Promise.all([
      apiClient.get("/retry-one", { adapter }),
      apiClient.get("/retry-two", { adapter }),
    ]);

    expect(supabaseMocks.auth.refreshSession).toHaveBeenCalledOnce();
    expect(attempts.get("/retry-one")).toBe(2);
    expect(attempts.get("/retry-two")).toBe(2);
    expect(first.config.headers.Authorization).toBe("Bearer new-access-token");
    expect(second.config.headers.Authorization).toBe("Bearer new-access-token");
  });
});
