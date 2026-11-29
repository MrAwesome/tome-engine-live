import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { clearToasts, showToast, ToastHost } from "./toast";

describe("ToastHost", () => {
  afterEach(() => {
    clearToasts();
    vi.useRealTimers();
  });

  it("renders and dismisses a notification", () => {
    render(<ToastHost />);

    act(() => {
      showToast("Character saved.", { tone: "success", duration: 0 });
    });

    expect(screen.getByText("Character saved.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss notification" }));
    expect(screen.queryByText("Character saved.")).not.toBeInTheDocument();
  });

  it("auto-dismisses after the configured duration", () => {
    vi.useFakeTimers();
    render(<ToastHost />);

    act(() => {
      showToast("Settings reset.", { duration: 1000 });
    });
    expect(screen.getByText("Settings reset.")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.queryByText("Settings reset.")).not.toBeInTheDocument();
  });

  it("keeps only the newest four notifications", () => {
    render(<ToastHost />);
    act(() => {
      for (let index = 1; index <= 6; index += 1) {
        showToast(`Notice ${index}`, { duration: 0 });
      }
    });
    expect(screen.queryByText("Notice 1")).not.toBeInTheDocument();
    expect(screen.queryByText("Notice 2")).not.toBeInTheDocument();
    expect(screen.getByText("Notice 6")).toBeInTheDocument();
  });
});
