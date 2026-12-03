import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AdeptToggle } from "./adept-toggle";

describe("AdeptToggle", () => {
  it("takes its accessible name from the visible label and explains the preset bundle swap", () => {
    render(<AdeptToggle adept={false} onChange={vi.fn()} />);

    const toggle = screen.getByRole("checkbox", { name: "Adept" });
    expect(toggle).not.toBeChecked();
    expect(toggle).toHaveAccessibleDescription(
      /swaps the cached preset bundle/i,
    );
    expect(
      screen.getByText(/swaps the cached preset bundle/i),
    ).toBeInTheDocument();
  });

  it("reports the checked state through setAdept", () => {
    const setAdept = vi.fn();

    render(<AdeptToggle adept={false} onChange={setAdept} />);
    fireEvent.click(screen.getByRole("checkbox", { name: "Adept" }));

    expect(setAdept).toHaveBeenCalledWith(true);
  });

  it("reports a toggle off from the checked state", () => {
    const setAdept = vi.fn();

    render(<AdeptToggle adept onChange={setAdept} />);
    expect(screen.getByRole("checkbox", { name: "Adept" })).toBeChecked();
    fireEvent.click(screen.getByRole("checkbox", { name: "Adept" }));

    expect(setAdept).toHaveBeenCalledWith(false);
  });

  it("toggles when the hint text is clicked", () => {
    const setAdept = vi.fn();

    render(<AdeptToggle adept={false} onChange={setAdept} />);
    fireEvent.click(screen.getByText(/swaps the cached preset bundle/i));

    expect(setAdept).toHaveBeenCalledTimes(1);
    expect(setAdept).toHaveBeenCalledWith(true);
  });
});
