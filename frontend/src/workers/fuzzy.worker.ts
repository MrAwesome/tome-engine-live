/**
 * Fuzzy search worker entry point.
 *
 * Vite instantiates this as a module worker. The protocol lives in
 * `features/search/index/worker-protocol.ts`; this file is only the worker
 * boundary.
 */

import { FuzzyWorkerController } from "../features/search/index/worker-protocol";
import type {
  FuzzyWorkerRequest,
  FuzzyWorkerResponse,
} from "../features/search/index/worker-protocol";

interface FuzzyWorkerScope {
  postMessage(message: FuzzyWorkerResponse): void;
  addEventListener(
    type: "message",
    listener: (event: MessageEvent<FuzzyWorkerRequest>) => void,
  ): void;
}

const scope = self as unknown as FuzzyWorkerScope;
const controller = new FuzzyWorkerController();

scope.addEventListener("message", (event) => {
  scope.postMessage(controller.handle(event.data));
});
