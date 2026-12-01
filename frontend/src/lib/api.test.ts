import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, getVault, normalizeApiError } from "./api";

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

describe("request error bodies", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("uses a legacy {error} body instead of showing raw JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ error: "Vault character not found" }), {
          status: 404,
          statusText: "Not Found",
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(
      getVault("https://te4.org/characters/1/nobody"),
    ).rejects.toMatchObject({
      name: "ApiError",
      message: "Vault character not found",
      status: 404,
      code: "http_404",
    });
  });

  it("falls back to plain text when the body is not JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("upstream exploded", { status: 502 })),
    );

    await expect(
      getVault("https://te4.org/characters/1/nobody"),
    ).rejects.toMatchObject({ message: "upstream exploded", code: "http_502" });
  });
});
