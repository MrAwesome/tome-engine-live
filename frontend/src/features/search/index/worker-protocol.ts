/**
 * Message protocol for the fuzzy search Web Worker.
 *
 * The worker owns a single `FuzzySearchIndex`. The UI sends one `build` request
 * after loading `/builder/catalog`, then `search` requests per keystroke. All
 * messages are plain structured-clone-safe objects.
 */

import type { Catalog } from "../../../lib/types";
import { FuzzySearchIndex } from "./fuzzy-index";
import type { SearchHit } from "./types";

export type FuzzyWorkerRequest =
  | { type: "build"; catalog: Catalog }
  | { type: "search"; query: string; limit?: number };

export type FuzzyWorkerErrorCode =
  | "bad_request"
  | "not_ready"
  | "build_failed";

export type FuzzyWorkerResponse =
  | { type: "indexed"; talentCount: number; categoryCount: number }
  | { type: "results"; query: string; hits: SearchHit[] }
  | { type: "error"; code: FuzzyWorkerErrorCode; message: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function errorResponse(
  code: FuzzyWorkerErrorCode,
  message: string,
): FuzzyWorkerResponse {
  return { type: "error", code, message };
}

export class FuzzyWorkerController {
  private index: FuzzySearchIndex | null = null;

  handle(request: unknown): FuzzyWorkerResponse {
    if (!isRecord(request) || typeof request.type !== "string") {
      return errorResponse("bad_request", "Request must be an object with a type");
    }

    if (request.type === "build") {
      if (!isRecord(request.catalog)) {
        return errorResponse("bad_request", "build requires a catalog object");
      }

      try {
        this.index = new FuzzySearchIndex(request.catalog as unknown as Catalog);
      } catch (error) {
        return errorResponse(
          "build_failed",
          error instanceof Error ? error.message : "Could not build search index",
        );
      }

      return {
        type: "indexed",
        talentCount: this.index.talentCount,
        categoryCount: this.index.categoryCount,
      };
    }

    if (request.type === "search") {
      if (typeof request.query !== "string") {
        return errorResponse("bad_request", "search requires a query string");
      }

      if (
        request.limit !== undefined &&
        (typeof request.limit !== "number" || !Number.isFinite(request.limit))
      ) {
        return errorResponse("bad_request", "search limit must be a finite number");
      }

      if (!this.index) {
        return errorResponse(
          "not_ready",
          "Search index is not ready; send a build request first",
        );
      }

      const hits = this.index.search(request.query, { limit: request.limit });
      return { type: "results", query: request.query, hits };
    }

    return errorResponse(
      "bad_request",
      `Unknown request type: ${String(request.type)}`,
    );
  }
}
