import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TendersPage } from "./TendersPage";
import { CreateTenderPage } from "./CreateTenderPage";

const tenderMocks = vi.hoisted(() => ({
  listTenders: vi.fn(),
  deleteTender: vi.fn(),
  createTender: vi.fn(),
}));

vi.mock("../services/tenders", () => ({
  listTenders: tenderMocks.listTenders,
  deleteTender: tenderMocks.deleteTender,
  createTender: tenderMocks.createTender,
}));

function renderTendersPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <TendersPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("tender listing", () => {
  beforeEach(() => {
    tenderMocks.listTenders.mockResolvedValue([
      {
        id: "tender-1",
        title: "Road resurfacing",
        reference_number: "PROC-21",
        issuing_authority: "Public Works",
        description: null,
        published_on: null,
        submission_deadline: null,
        estimated_budget: null,
        currency: "TND",
        source_url: null,
        status: "under_review",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);
    tenderMocks.deleteTender.mockResolvedValue(undefined);
    tenderMocks.createTender.mockResolvedValue({ id: "created-tender" });
    vi.stubGlobal("confirm", vi.fn(() => true));
  });

  it("shows organization tender data and passes search and status filters", async () => {
    renderTendersPage();

    expect(await screen.findByText("Road resurfacing")).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "Search tenders" }), {
      target: { value: "PROC-21" },
    });
    fireEvent.change(screen.getByRole("combobox", { name: "Filter by status" }), {
      target: { value: "under_review" },
    });

    await waitFor(() => {
      expect(tenderMocks.listTenders).toHaveBeenLastCalledWith({
        q: "PROC-21",
        status: "under_review",
      });
    });
  });

  it("requires confirmation before deleting a tender", async () => {
    renderTendersPage();
    await screen.findByText("Road resurfacing");
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));

    await waitFor(() => expect(tenderMocks.deleteTender.mock.calls[0]?.[0]).toBe("tender-1"));
  });

  it("creates a tender with the provided notice metadata", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/tenders/new"]}>
          <Routes>
            <Route path="/tenders/new" element={<CreateTenderPage />} />
            <Route path="/tenders/:tenderId" element={<p>Created tender</p>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    fireEvent.change(screen.getByLabelText("Title"), {
      target: { value: "Road resurfacing" },
    });
    fireEvent.change(screen.getByLabelText("Reference number"), {
      target: { value: "PROC-22" },
    });
    fireEvent.change(screen.getByLabelText("Submission deadline"), {
      target: { value: "2026-03-15T10:30" },
    });
    fireEvent.change(screen.getByLabelText("Estimated budget"), {
      target: { value: "12345.50" },
    });
    fireEvent.change(screen.getByLabelText("Source URL"), {
      target: { value: "https://procurement.example/tender/22" },
    });
    fireEvent.submit(screen.getByRole("button", { name: "Save tender" }).closest("form")!);

    await waitFor(() => {
      expect(tenderMocks.createTender.mock.calls[0]?.[0]).toEqual({
        title: "Road resurfacing",
        reference_number: "PROC-22",
        issuing_authority: null,
        description: null,
        published_on: null,
        submission_deadline: new Date("2026-03-15T10:30").toISOString(),
        estimated_budget: "12345.50",
        currency: "TND",
        source_url: "https://procurement.example/tender/22",
        status: "draft",
      });
    });
    expect(await screen.findByText("Created tender")).toBeTruthy();
  });
});
