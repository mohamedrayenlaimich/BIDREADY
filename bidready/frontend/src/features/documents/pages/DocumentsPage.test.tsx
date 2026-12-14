import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DocumentsPage } from "./DocumentsPage";

const documentMocks = vi.hoisted(() => ({
  listDocuments: vi.fn(),
  uploadDocument: vi.fn(),
  downloadDocument: vi.fn(),
  deleteDocument: vi.fn(),
  listAllTenders: vi.fn(),
}));

vi.mock("../services/documents", () => ({
  listDocuments: documentMocks.listDocuments,
  uploadDocument: documentMocks.uploadDocument,
  downloadDocument: documentMocks.downloadDocument,
  deleteDocument: documentMocks.deleteDocument,
}));

vi.mock("../../tenders/services/tenders", () => ({
  listAllTenders: documentMocks.listAllTenders,
}));

function renderDocumentsPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <DocumentsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("document library", () => {
  beforeEach(() => {
    documentMocks.listDocuments.mockResolvedValue([]);
    documentMocks.uploadDocument.mockResolvedValue({
      id: "document-1",
      scope: "company",
      tender_id: null,
      name: "tax-certificate.pdf",
      media_type: "application/pdf",
      category: "tax_certificate",
      description: null,
      issue_date: null,
      expiration_date: null,
      uploaded_at: "2026-01-01T00:00:00Z",
      expired: false,
    });
    documentMocks.listAllTenders.mockResolvedValue([]);
  });

  it("uploads a selected company evidence file and reports success", async () => {
    renderDocumentsPage();
    await screen.findByText("No documents uploaded");
    const file = new File(["%PDF-1.7 content"], "tax-certificate.pdf", {
      type: "application/pdf",
    });
    const fileInput = screen.getByLabelText(/File/) as HTMLInputElement;
    await userEvent.upload(fileInput, file);
    expect(fileInput.files?.[0]?.name).toBe(file.name);
    fireEvent.submit(fileInput.closest("form")!);

    await waitFor(() => expect(documentMocks.uploadDocument).toHaveBeenCalledOnce());
    const submitted = documentMocks.uploadDocument.mock.calls[0]?.[0] as FormData;
    expect(submitted.get("scope")).toBe("company");
    expect(submitted.get("category")).toBe("other");
    expect(submitted.get("file")).toBe(file);
    expect((await screen.findByRole("status")).textContent).toContain("Document uploaded securely.");
  });

  it("blocks company evidence with an expiration date before its issue date", async () => {
    renderDocumentsPage();
    await screen.findByText("No documents uploaded");
    const file = new File(["%PDF-1.7 content"], "tax-certificate.pdf", {
      type: "application/pdf",
    });
    const fileInput = screen.getByLabelText(/File/) as HTMLInputElement;
    await userEvent.upload(fileInput, file);
    expect(fileInput.files?.[0]?.name).toBe(file.name);
    fireEvent.change(screen.getByLabelText("Issue date"), {
      target: { value: "2026-05-01" },
    });
    fireEvent.change(screen.getByLabelText("Expiration date"), {
      target: { value: "2026-04-30" },
    });
    fireEvent.submit(fileInput.closest("form")!);

    expect((await screen.findByRole("alert")).textContent).toContain(
      "Expiration date cannot be earlier than issue date.",
    );
    expect(documentMocks.uploadDocument).not.toHaveBeenCalled();
  });
});
