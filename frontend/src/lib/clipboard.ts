/**
 * Clipboard helper for deep-link copy actions.
 *
 * `navigator.clipboard` is unavailable on some plain-HTTP deployments (the VPS
 * is served over HTTP on the WireGuard address), so fall back to a hidden
 * textarea plus `execCommand("copy")`. Callers show their own toast from the
 * returned result.
 */

export type CopyTextResult =
  | { ok: true; method: "clipboard" | "execCommand" }
  | { ok: false; text: string };

export async function copyText(text: string): Promise<CopyTextResult> {
  const clipboard =
    typeof navigator !== "undefined" ? navigator.clipboard : undefined;
  if (clipboard && typeof clipboard.writeText === "function") {
    try {
      await clipboard.writeText(text);
      return { ok: true, method: "clipboard" };
    } catch {
      // Fall through to the legacy path.
    }
  }

  if (typeof document === "undefined" || !document.body) {
    return { ok: false, text };
  }

  let textarea: HTMLTextAreaElement | null = null;
  try {
    textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.setAttribute("aria-hidden", "true");
    textarea.style.position = "fixed";
    textarea.style.top = "0";
    textarea.style.left = "-9999px";
    document.body.appendChild(textarea);
    textarea.select();
    textarea.setSelectionRange(0, text.length);
    const copied =
      typeof document.execCommand === "function" &&
      document.execCommand("copy");
    return copied
      ? { ok: true, method: "execCommand" }
      : { ok: false, text };
  } catch {
    return { ok: false, text };
  } finally {
    textarea?.remove();
  }
}
