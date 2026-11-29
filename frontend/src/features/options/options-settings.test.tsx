import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import {
  defaultSettings,
  loadSettings,
  updateSettings,
  type BuilderSettings,
  type SettingsStorage,
} from "../../lib/settings";
import {
  OptionsSettings,
  OptionsSettingsPanel,
} from "./options-settings";

interface MemoryStorage extends SettingsStorage {
  data: Map<string, string>;
}

function createMemoryStorage(): MemoryStorage {
  const data = new Map<string, string>();
  return {
    data,
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => {
      data.set(key, value);
    },
    removeItem: (key) => {
      data.delete(key);
    },
  };
}

function Harness({
  onClearLocalData,
  onChange,
}: {
  onClearLocalData?: () => void | Promise<void>;
  onChange?: (patch: Partial<BuilderSettings>) => void;
}) {
  const [settings, setSettings] = useState<BuilderSettings>(() =>
    defaultSettings(),
  );

  return (
    <OptionsSettings
      settings={settings}
      onChange={(patch) => {
        setSettings((current) => updateSettings(current, patch));
        onChange?.(patch);
      }}
      onResetSettings={() => setSettings(defaultSettings())}
      onClearLocalData={onClearLocalData}
    />
  );
}

describe("OptionsSettings", () => {
  it("renders stored defaults with labelled controls", () => {
    render(<Harness />);

    expect(screen.getByLabelText("Hover preview delay")).toHaveValue(180);
    expect(screen.getByLabelText("Grouping threshold")).toHaveValue(8);
    expect(screen.getByLabelText("Fuzzy typo limit")).toHaveValue(2);
    expect(
      screen.getByLabelText("Include talent IDs in fuzzy search"),
    ).toBeChecked();
    expect(screen.getByLabelText("Default search scope")).toHaveValue(
      "available",
    );
    expect(
      screen.getByLabelText("Show hidden and debug talents"),
    ).not.toBeChecked();
    expect(
      screen.getByLabelText("Allow raw talent levels above 5"),
    ).not.toBeChecked();
    expect(
      screen.getByLabelText("Show debug and connection panel"),
    ).not.toBeChecked();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Changes save automatically",
    );
  });

  it("commits numeric settings on blur and clamps out-of-range input", () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    const delay = screen.getByLabelText("Hover preview delay");
    fireEvent.change(delay, { target: { value: "320" } });
    fireEvent.blur(delay);

    expect(onChange).toHaveBeenLastCalledWith({ hoverDelayMs: 320 });
    expect(screen.getByLabelText("Hover preview delay")).toHaveValue(320);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Saved in this browser.",
    );

    const threshold = screen.getByLabelText("Grouping threshold");
    fireEvent.change(threshold, { target: { value: "999" } });
    fireEvent.blur(threshold);

    expect(onChange).toHaveBeenLastCalledWith({ groupThreshold: 50 });
    expect(screen.getByLabelText("Grouping threshold")).toHaveValue(50);

    const fuzzy = screen.getByLabelText("Fuzzy typo limit");
    fireEvent.change(fuzzy, { target: { value: "9" } });
    fireEvent.keyDown(fuzzy, { key: "Enter" });

    expect(onChange).toHaveBeenLastCalledWith({ fuzzyThreshold: 3 });
  });

  it("updates toggles and the default search scope", () => {
    render(<Harness />);

    fireEvent.click(
      screen.getByLabelText("Include talent IDs in fuzzy search"),
    );
    expect(
      screen.getByLabelText("Include talent IDs in fuzzy search"),
    ).not.toBeChecked();

    fireEvent.change(screen.getByLabelText("Default search scope"), {
      target: { value: "all" },
    });
    expect(screen.getByLabelText("Default search scope")).toHaveValue("all");

    fireEvent.click(
      screen.getByLabelText("Show hidden and debug talents"),
    );
    expect(
      screen.getByLabelText("Show hidden and debug talents"),
    ).toBeChecked();

    fireEvent.click(
      screen.getByLabelText("Allow raw talent levels above 5"),
    );
    expect(
      screen.getByLabelText("Allow raw talent levels above 5"),
    ).toBeChecked();

    fireEvent.click(
      screen.getByLabelText("Show debug and connection panel"),
    );
    expect(
      screen.getByLabelText("Show debug and connection panel"),
    ).toBeChecked();
  });

  it("restores defaults from the reset action", () => {
    render(<Harness />);

    fireEvent.click(
      screen.getByLabelText("Show hidden and debug talents"),
    );
    fireEvent.change(screen.getByLabelText("Default search scope"), {
      target: { value: "known" },
    });

    fireEvent.click(
      screen.getByRole("button", { name: "Reset settings to defaults" }),
    );

    expect(
      screen.getByLabelText("Show hidden and debug talents"),
    ).not.toBeChecked();
    expect(screen.getByLabelText("Default search scope")).toHaveValue(
      "available",
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "Settings reset to defaults.",
    );
  });

  it("asks for confirmation before clearing all local data", async () => {
    const onClearLocalData = vi.fn(async () => {});
    render(<Harness onClearLocalData={onClearLocalData} />);

    fireEvent.click(
      screen.getByRole("button", { name: "Clear all local data" }),
    );

    expect(onClearLocalData).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent("Confirm to continue");

    fireEvent.click(
      screen.getByRole("button", { name: "Confirm clear all local data" }),
    );

    await waitFor(() => expect(onClearLocalData).toHaveBeenCalledTimes(1));
    expect(screen.getByRole("status")).toHaveTextContent("Local data cleared.");
  });

  it("cancels the clear confirmation without touching local data", () => {
    const onClearLocalData = vi.fn();
    render(<Harness onClearLocalData={onClearLocalData} />);

    fireEvent.click(
      screen.getByRole("button", { name: "Clear all local data" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(onClearLocalData).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Clear all local data" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Changes save automatically",
    );
  });

  it("reports a failed clear", async () => {
    const onClearLocalData = vi.fn(async () => {
      throw new Error("blocked");
    });
    render(<Harness onClearLocalData={onClearLocalData} />);

    fireEvent.click(
      screen.getByRole("button", { name: "Clear all local data" }),
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Confirm clear all local data" }),
    );

    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent(
        "Could not clear local data",
      ),
    );
  });

  it("keeps the same controls and status node when a setting saves", () => {
    const { container } = render(<Harness />);

    const status = screen.getByRole("status");
    const countControls = () =>
      container.querySelectorAll("fieldset, input, select, button").length;
    const before = countControls();

    fireEvent.click(
      screen.getByLabelText("Show hidden and debug talents"),
    );

    expect(screen.getByRole("status")).toBe(status);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Saved in this browser.",
    );
    expect(countControls()).toBe(before);
  });
});

describe("OptionsSettingsPanel", () => {
  it("loads stored settings and persists changes", () => {
    const storage = createMemoryStorage();
    const { unmount } = render(<OptionsSettingsPanel storage={storage} />);

    fireEvent.click(
      screen.getByLabelText("Show hidden and debug talents"),
    );

    expect(loadSettings(storage).showHiddenTalents).toBe(true);

    unmount();
    render(<OptionsSettingsPanel storage={storage} />);

    expect(
      screen.getByLabelText("Show hidden and debug talents"),
    ).toBeChecked();
  });

  it("removes the stored entry when settings are reset", () => {
    const storage = createMemoryStorage();
    render(<OptionsSettingsPanel storage={storage} />);

    fireEvent.click(
      screen.getByLabelText("Allow raw talent levels above 5"),
    );
    expect(storage.data.size).toBe(1);

    fireEvent.click(
      screen.getByRole("button", { name: "Reset settings to defaults" }),
    );

    expect(storage.data.size).toBe(0);
    expect(
      screen.getByLabelText("Allow raw talent levels above 5"),
    ).not.toBeChecked();
  });
});
