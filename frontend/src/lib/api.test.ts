import { describe, expect, it } from "vitest";

import { ApiError, normalizeApiError } from "./api";

describe("normalizeApiError", () => {
  it("keeps the contract envelope for ApiError", () => {
    const error = new ApiError({ error: "unknown endpoint", code: "not_found" }, 404);
    expect(normalizeApiError(error)).toEqual({
      error: "unknown endpoint",
      code: "not_found",
    });
  });

  it("normalizes arbitrary errors", () => {
    expect(normalizeApiError(new Error("boom")).code).toBe("unknown_error");
    expect(normalizeApiError(undefined)).toEqual({
      error: "unexpected error",
      code: "unknown_error",
    });
  });
});
