import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { CharacterDoc } from "../../../lib/types";
import { SearchScopeControls } from "./search-scope-controls";
import { SEARCH_SCOPE_STORAGE_KEY, rememberScope, type ScopeStorage } from "./storage";
import { useSearchScope } from "./use-search-scope";

const character = { name: "Aeryn" } as CharacterDoc;

class MemoryStorage implements ScopeStorage {
  values = new Map<string, string>();

  getItem(key: string): string | null {
    return this.values.get(key) ?? null;
  }

  setItem(key: string, value: string): void {
    this.values.set(key, value);
  }
}

describe("SearchScopeControls", () => {
  it("forces All and disables character-only scopes in preset mode", () => {
    const onChange = vi.fn();

    render(
      <SearchScopeControls
        character={null}
        scope="known"
        onChange={onChange}
      />,
    );

    expect(screen.getByRole("radio", { name: /All/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /Available/ })).toBeDisabled();
    expect(screen.getByRole("radio", { name: /Known/ })).toBeDisabled();
    expect(screen.getByText("Preset mode")).toBeInTheDocument();
  });

  it("shows the character-mode indicator", () => {
    const onChange = vi.fn();

    render(
      <SearchScopeControls
        character={character}
        scope="known"
        onChange={onChange}
      />,
    );

    expect(screen.getByRole("radio", { name: /Known/ })).toBeChecked();
    expect(screen.getByText("Character mode")).toBeInTheDocument();
    expect(screen.getByText("Aeryn")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Reset to Available" }),
    ).not.toBeInTheDocument();
  });

  it("renders a caller action on the right of the scope header", () => {
    const { container } = render(
      <SearchScopeControls
        character={null}
        scope="all"
        onChange={vi.fn()}
        action={<button type="button">Action</button>}
      />,
    );

    const header = container.querySelector(".search-filters__header");
    const action = screen.getByRole("button", { name: "Action" });

    expect(header).toContainElement(action);
    expect(container.querySelector(".search-filters__action")).toContainElement(
      action,
    );
  });

  it("reports a scope change", () => {
    const onChange = vi.fn();

    render(
      <SearchScopeControls
        character={character}
        scope="known"
        onChange={onChange}
      />,
    );

    fireEvent.click(screen.getByRole("radio", { name: /Available/ }));

    expect(onChange).toHaveBeenCalledWith("available");
  });
});

describe("useSearchScope", () => {
  it("remembers character choices and restores them after preset mode", () => {
    const storage = new MemoryStorage();
    rememberScope("known", storage);

    const { result, rerender } = renderHook(
      ({ current }: { current: CharacterDoc | null }) =>
        useSearchScope(current, { storage }),
      { initialProps: { current: null as CharacterDoc | null } },
    );

    expect(result.current.scope).toBe("all");

    rerender({ current: character });
    expect(result.current.scope).toBe("known");

    act(() => result.current.setScope("available"));
    expect(result.current.scope).toBe("available");
    expect(storage.getItem(SEARCH_SCOPE_STORAGE_KEY)).toBe("available");

    rerender({ current: null });
    expect(result.current.scope).toBe("all");

    rerender({ current: character });
    expect(result.current.scope).toBe("available");
  });
});
