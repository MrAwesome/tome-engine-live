/**
 * Tiny global toast queue.
 *
 * The app is deliberately framework-light outside React, so callers use
 * `showToast` from event handlers and `ToastHost` renders the queue once in the
 * shell. Auto-dismiss timers are intentionally generous; errors can be closed
 * by hand and remain readable.
 */

import { useEffect, useState } from "react";

import "./toast.css";

export type ToastTone = "info" | "success" | "error";

export interface Toast {
  id: number;
  message: string;
  tone: ToastTone;
}

export interface ToastOptions {
  tone?: ToastTone;
  /** Milliseconds before auto-dismiss; 0 keeps the toast until closed. */
  duration?: number;
}

type Listener = (toasts: readonly Toast[]) => void;

const listeners = new Set<Listener>();
let current: Toast[] = [];
let nextId = 1;

function emit() {
  for (const listener of listeners) listener(current);
}

function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  listener(current);
  return () => {
    listeners.delete(listener);
  };
}

export function showToast(message: string, options: ToastOptions = {}): number {
  const id = nextId++;
  const toast: Toast = {
    id,
    message,
    tone: options.tone ?? "info",
  };
  current = [...current, toast].slice(-4);
  emit();

  const duration = options.duration ?? (toast.tone === "error" ? 9000 : 4500);
  if (duration > 0) {
    window.setTimeout(() => dismissToast(id), duration);
  }
  return id;
}

export function dismissToast(id: number): void {
  const next = current.filter((toast) => toast.id !== id);
  if (next.length === current.length) return;
  current = next;
  emit();
}

export function clearToasts(): void {
  if (current.length === 0) return;
  current = [];
  emit();
}

export function ToastHost() {
  const [toasts, setToasts] = useState<readonly Toast[]>(current);
  useEffect(() => subscribe(setToasts), []);

  if (toasts.length === 0) return null;

  return (
    <div className="toast-host" aria-live="polite" aria-atomic="false">
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className="toast"
          data-tone={toast.tone}
          role={toast.tone === "error" ? "alert" : "status"}
        >
          <span className="toast__message">{toast.message}</span>
          <button
            type="button"
            className="toast__close"
            aria-label="Dismiss notification"
            onClick={() => dismissToast(toast.id)}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
      ))}
    </div>
  );
}
