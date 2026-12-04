import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AdeptToggle, type AdeptControlState } from "./adept-toggle";

const presetControl: AdeptControlState = {
  hasCharacter: false,
  learned: false,
  disabled: false,
  disabledReason: null,
  helpText: "Shows preset descriptions with Adept's bonus talent levels.",
};

describe("AdeptToggle", () => {
  it("uses the plain Adept label and one sentence of help", () => {
    render(<AdeptToggle adept={false} onChange={vi.fn()} />);

    const toggle = screen.getByRole("checkbox", { name: "Adept" });
    expect(toggle).not.toBeChecked();
    expect(toggle).toHaveAccessibleDescription(
      /preset descriptions with Adept's bonus talent levels/i,
    );
    expect(
      screen.getByText(/preset descriptions with Adept's bonus talent levels/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/cached preset bundle|materialise|non-canonical/i),
    ).not.toBeInTheDocument();
  });

  it("reports the checked state through onChange", () => {
    const onChange = vi.fn();

    render(<AdeptToggle adept={false} onChange={onChange} />);
    fireEvent.click(screen.getByRole("checkbox", { name: "Adept" }));

    expect(onChange).toHaveBeenCalledWith(true);
  });

  it("reports a toggle off from the checked state", () => {
    const onChange = vi.fn();

    render(<AdeptToggle adept onChange={onChange} />);
    expect(screen.getByRole("checkbox", { name: "Adept" })).toBeChecked();
    fireEvent.click(screen.getByRole("checkbox", { name: "Adept" }));

    expect(onChange).toHaveBeenCalledWith(false);
  });

  it("toggles when the hint text is clicked", () => {
    const onChange = vi.fn();

    render(<AdeptToggle adept={false} onChange={onChange} />);
    fireEvent.click(
      screen.getByText(/preset descriptions with Adept's bonus talent levels/i),
    );

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it("shows the character state and disables with a plain reason", () => {
    render(
      <AdeptToggle
        adept={false}
        onChange={vi.fn()}
        control={{
          hasCharacter: true,
          learned: false,
          disabled: true,
          disabledReason: "Not enough prodigy points.",
          helpText: "Learn Adept to add its bonus talent levels to this character.",
        }}
      />,
    );

    const toggle = screen.getByRole("checkbox", { name: "Adept" });
    expect(toggle).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Not enough prodigy points.",
    );
    expect(screen.getByText(/Learn Adept to add/i)).toBeInTheDocument();
  });

  it("reflects a learned character and allows unlearning", () => {
    const onChange = vi.fn();
    render(
      <AdeptToggle
        adept
        onChange={onChange}
        control={{
          ...presetControl,
          hasCharacter: true,
          learned: true,
          helpText: "Adept is learned for this character.",
        }}
      />,
    );

    const toggle = screen.getByRole("checkbox", { name: "Adept" });
    expect(toggle).toBeChecked();
    expect(toggle).toBeEnabled();
    fireEvent.click(toggle);
    expect(onChange).toHaveBeenCalledWith(false);
  });
});
