import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AdeptToggle } from "./adept-toggle";

describe("AdeptToggle", () => {
  it("labels the toggle and explains the preset bundle swap", () => {
    render(<AdeptToggle adept={false} onChange={vi.fn()} />);

    expect(
      screen.getByRole("checkbox", { name: "Adept preset bundle" }),
    ).not.toBeChecked();
    expect(
      screen.getByText(/swaps the cached preset bundle/i),
    ).toBeInTheDocument();
  });

  it("reports the checked state through setAdept", () => {
    const setAdept = vi.fn();

    render(<AdeptToggle adept={false} onChange={setAdept} />);
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Adept preset bundle" }),
    );

    expect(setAdept).toHaveBeenCalledWith(true);
  });

  it("reports a toggle off from the checked state", () => {
    const setAdept = vi.fn();

    render(<AdeptToggle adept onChange={setAdept} />);
    expect(
      screen.getByRole("checkbox", { name: "Adept preset bundle" }),
    ).toBeChecked();
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Adept preset bundle" }),
    );

    expect(setAdept).toHaveBeenCalledWith(false);
  });
});
