import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { OnboardingPage } from "./OnboardingPage";

const onboardingMocks = vi.hoisted(() => ({
  getCurrentOrganization: vi.fn(),
  createOrganization: vi.fn(),
  signOut: vi.fn(),
}));

vi.mock("../../auth/services/AuthProvider", () => ({
  useAuth: () => ({
    session: { user: { id: "supabase-user-id" } },
    signOut: onboardingMocks.signOut,
  }),
}));

vi.mock("../../organizations/services/organizations", () => ({
  getCurrentOrganization: onboardingMocks.getCurrentOrganization,
  createOrganization: onboardingMocks.createOrganization,
}));

function renderOnboardingPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/onboarding"]}>
        <Routes>
          <Route path="/onboarding" element={<OnboardingPage />} />
          <Route path="/" element={<p>Dashboard</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function fillCompanyForm() {
  const fields: Record<string, string> = {
    "Company name": "Northstar Engineering",
    "Legal or business identifier": "1234567/A",
    Industry: "Engineering",
    "Business address": "Tunis, Tunisia",
    "Contact email": "contact@northstar.example",
    "Phone number": "+216 71 000 000",
  };
  for (const [label, value] of Object.entries(fields)) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
}

describe("organization onboarding", () => {
  beforeEach(() => {
    onboardingMocks.getCurrentOrganization.mockRejectedValue({
      isAxiosError: true,
      response: { status: 404 },
    });
    onboardingMocks.createOrganization.mockResolvedValue({ id: "organization-id" });
  });

  it("submits all company details and routes the owner to the dashboard", async () => {
    renderOnboardingPage();
    await screen.findByLabelText("Company name");
    fillCompanyForm();
    fireEvent.click(screen.getByRole("button", { name: "Create workspace" }));

    await waitFor(() => {
      expect(onboardingMocks.createOrganization.mock.calls[0]?.[0]).toEqual({
        name: "Northstar Engineering",
        legal_identifier: "1234567/A",
        industry: "Engineering",
        address: "Tunis, Tunisia",
        contact_email: "contact@northstar.example",
        phone_number: "+216 71 000 000",
      });
    });
    expect(await screen.findByText("Dashboard")).toBeTruthy();
  });

  it("shows a backend validation message instead of a generic request error", async () => {
    onboardingMocks.createOrganization.mockRejectedValue({
      isAxiosError: true,
      response: {
        status: 422,
        data: { detail: "The business identifier is invalid." },
      },
    });
    renderOnboardingPage();
    await screen.findByLabelText("Company name");
    fillCompanyForm();
    fireEvent.click(screen.getByRole("button", { name: "Create workspace" }));

    expect(
      await screen.findByText("The business identifier is invalid."),
    ).toBeTruthy();
  });
});
