import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthPage } from "./AuthPage";

const authMocks = vi.hoisted(() => ({
  signIn: vi.fn(),
  signUp: vi.fn(),
  signOut: vi.fn(),
}));

vi.mock("../services/AuthProvider", () => ({
  useAuth: () => ({
    session: null,
    isLoading: false,
    isConfigured: true,
    signIn: authMocks.signIn,
    signUp: authMocks.signUp,
    signOut: authMocks.signOut,
  }),
}));

function renderAuthPage(mode: "login" | "register") {
  const path = mode === "login" ? "/login" : "/register";
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route path="/onboarding" element={<p>Onboarding form</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("authentication forms", () => {
  beforeEach(() => {
    authMocks.signIn.mockResolvedValue(undefined);
    authMocks.signUp.mockResolvedValue(true);
  });

  it("submits valid login credentials and navigates to onboarding", async () => {
    renderAuthPage("login");
    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "owner@example.test" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "correct-horse-battery" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(authMocks.signIn).toHaveBeenCalledWith(
        "owner@example.test",
        "correct-horse-battery",
      );
    });
    expect(await screen.findByText("Onboarding form")).toBeTruthy();
  });

  it("submits registration details and routes signed-in users to onboarding", async () => {
    renderAuthPage("register");
    fireEvent.change(screen.getByLabelText("Full name"), {
      target: { value: "Amina Ben Ali" },
    });
    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "amina@example.test" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "correct-horse-battery" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() => {
      expect(authMocks.signUp).toHaveBeenCalledWith(
        "amina@example.test",
        "correct-horse-battery",
        "Amina Ben Ali",
      );
    });
    expect(await screen.findByText("Onboarding form")).toBeTruthy();
  });

  it("shows a confirmation notice when registration requires email confirmation", async () => {
    authMocks.signUp.mockResolvedValue(false);
    renderAuthPage("register");
    fireEvent.change(screen.getByLabelText("Full name"), {
      target: { value: "Amina Ben Ali" },
    });
    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "amina@example.test" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "correct-horse-battery" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByText("Check your email to confirm your account, then sign in."),
    ).toBeTruthy();
  });
});
