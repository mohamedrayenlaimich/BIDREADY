import { describe, expect, it } from "vitest";
import { getApiErrorMessage, getApiErrorStatus } from "./api-client";

describe("API error handling", () => {
  it("extracts safe backend detail and status from Axios errors", () => {
    const error = {
      isAxiosError: true,
      response: {
        status: 403,
        data: { detail: "Organization access is required." },
      },
    };

    expect(getApiErrorStatus(error)).toBe(403);
    expect(getApiErrorMessage(error, "Fallback message")).toBe(
      "Organization access is required.",
    );
  });

  it("provides a connection-specific message when the API is unreachable", () => {
    const error = {
      isAxiosError: true,
      message: "Network Error",
      response: undefined,
    };

    expect(getApiErrorMessage(error, "Fallback message")).toContain(
      "Check the API connection",
    );
  });
});
