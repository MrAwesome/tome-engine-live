import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import catalogJson from "../../../../fixtures/catalog.json";
import type { Catalog } from "../../../lib/types";
import { FuzzySearchIndex } from "../index/fuzzy-index";
import type { SearchHit } from "../index/types";
import { SearchResults, type SearchResultHit } from "./results-list";

const catalog = catalogJson as unknown as Catalog;

const originalBase = import.meta.env.BASE_URL;

afterEach(() => {
  import.meta.env.BASE_URL = originalBase;
});

function fakeTalentHit(
  id: string,
  categoryId: string,
  categoryName: string,
  score: number,
): SearchHit {
  return {
    kind: "talent",
    id,
    label: id.replace(/^T_/, "").replace(/_/g, " "),
    categoryId,
    categoryName,
    score,
    match: "exact",
    matchedField: "name",
  };
}

describe("SearchResults", () => {
  it("shows a fuzzy typo hit and navigates to its category", () => {
    const hits = new FuzzySearchIndex(catalog).search("scoundrl");
    const onSelectCategory = vi.fn();

    expect(hits[0]).toMatchObject({
      kind: "category",
      id: "cunning/scoundrel",
      label: "scoundrel",
      match: "fuzzy",
      distance: 1,
    });

    render(
      <SearchResults
        hits={hits}
        query="scoundrl"
        onSelectTalent={() => {}}
        onSelectCategory={onSelectCategory}
      />,
    );

    const categoryNav = screen.getByRole("navigation", {
      name: "Matching categories",
    });
    const categoryButton = within(categoryNav).getByRole("button", {
      name: "Open category scoundrel",
    });

    expect(within(categoryButton).getByText(/typo · 1/)).toBeInTheDocument();

    fireEvent.click(categoryButton);

    expect(onSelectCategory).toHaveBeenCalledWith("cunning/scoundrel");
  });

  it("renders fuzzy talent rows and previews them on hover and focus", () => {
    const hits = new FuzzySearchIndex(catalog).search("flamee");
    const onHoverTalent = vi.fn();
    const onSelectTalent = vi.fn();

    expect(hits.some((hit) => hit.id === "T_FLAME")).toBe(true);

    render(
      <SearchResults
        hits={hits}
        query="flamee"
        activeTalentId="T_FLAME"
        onSelectTalent={onSelectTalent}
        onHoverTalent={onHoverTalent}
        onSelectCategory={() => {}}
      />,
    );

    const row = screen.getByText("T_FLAME").closest("button");
    expect(row).not.toBeNull();
    const rowButton = row as HTMLButtonElement;

    expect(rowButton).toHaveAttribute("aria-current", "true");
    expect(within(rowButton).getByText(/typo/)).toBeInTheDocument();

    fireEvent.mouseEnter(rowButton);
    expect(onHoverTalent).toHaveBeenLastCalledWith(
      expect.objectContaining({ id: "T_FLAME", kind: "talent" }),
    );

    fireEvent.mouseLeave(rowButton);
    expect(onHoverTalent).toHaveBeenLastCalledWith(null);

    fireEvent.focus(rowButton);
    expect(onHoverTalent).toHaveBeenLastCalledWith(
      expect.objectContaining({ id: "T_FLAME" }),
    );

    fireEvent.click(rowButton);
    expect(onSelectTalent).toHaveBeenCalledWith(
      expect.objectContaining({ id: "T_FLAME" }),
    );
  });

  it("groups eight matches but switches to a flat list at nine", () => {
    const eight: SearchHit[] = Array.from({ length: 8 }, (_, index) =>
      fakeTalentHit(`T_FIRE_${index}`, "spell/fire", "fire", 500 - index),
    );
    const nine: SearchHit[] = [
      ...eight,
      fakeTalentHit("T_FIRE_8", "spell/fire", "fire", 400),
    ];

    const onSelectCategory = vi.fn();
    const { rerender } = render(
      <SearchResults
        hits={eight}
        query="fire"
        onSelectTalent={() => {}}
        onSelectCategory={onSelectCategory}
      />,
    );

    expect(
      screen.getByRole("heading", { level: 3, name: "fire" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Open category fire" }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Open category fire" }));
    expect(onSelectCategory).toHaveBeenCalledWith("spell/fire");

    rerender(
      <SearchResults
        hits={nine}
        query="fire"
        onSelectTalent={() => {}}
        onSelectCategory={onSelectCategory}
      />,
    );

    expect(
      screen.queryByRole("heading", { level: 3, name: "fire" }),
    ).not.toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(9);
    expect(
      screen.getAllByRole("button", { name: "Open category fire" }),
    ).toHaveLength(9);
  });

  it("renders talent icons from /images/talents", () => {
    const hits: SearchResultHit[] = [
      {
        ...fakeTalentHit("T_FLAME", "spell/fire", "fire", 500),
        image: "flame.png",
      },
    ];

    render(
      <SearchResults
        hits={hits}
        query="flame"
        onSelectTalent={() => {}}
        onSelectCategory={() => {}}
      />,
    );

    const row = screen.getByText("T_FLAME").closest("button");
    expect(row).not.toBeNull();
    const icon = row?.querySelector<HTMLImageElement>(".results__icon img");
    expect(icon?.getAttribute("src")).toBe("/images/talents/flame.png");
    expect(icon?.getAttribute("alt")).toBe("");
  });

  it("prefixes talent icons with a project-style BASE_URL", () => {
    import.meta.env.BASE_URL = "/tome-builder/";
    const hits: SearchResultHit[] = [
      {
        ...fakeTalentHit("T_FLAME", "spell/fire", "fire", 500),
        image: "flame.png",
      },
    ];

    render(
      <SearchResults
        hits={hits}
        query="flame"
        onSelectTalent={() => {}}
        onSelectCategory={() => {}}
      />,
    );

    const row = screen.getByText("T_FLAME").closest("button");
    const icon = row?.querySelector<HTMLImageElement>(".results__icon img");
    expect(icon?.getAttribute("src")).toBe(
      "/tome-builder/images/talents/flame.png",
    );
  });

  it("keeps a resolved icon when a later render omits the catalog image", () => {
    const withImage: SearchResultHit[] = [
      {
        ...fakeTalentHit("T_FLAME", "spell/fire", "fire", 500),
        image: "flame.png",
      },
    ];
    const withoutImage = [fakeTalentHit("T_FLAME", "spell/fire", "fire", 500)];

    const { rerender } = render(
      <SearchResults
        hits={withImage}
        query="flame"
        onSelectTalent={() => {}}
        onSelectCategory={() => {}}
      />,
    );

    rerender(
      <SearchResults
        hits={withoutImage}
        query="flame"
        onSelectTalent={() => {}}
        onSelectCategory={() => {}}
      />,
    );

    const row = screen.getByText("T_FLAME").closest("button");
    const icon = row?.querySelector<HTMLImageElement>(".results__icon img");
    expect(icon?.getAttribute("src")).toBe("/images/talents/flame.png");
  });

  it("falls back once when an icon fails and stays stable on rerender", () => {
    const hits: SearchResultHit[] = [
      {
        ...fakeTalentHit("T_FLAME", "spell/fire", "fire", 500),
        image: "missing.png",
      },
    ];

    const { rerender } = render(
      <SearchResults
        hits={hits}
        query="flame"
        onSelectTalent={() => {}}
        onSelectCategory={() => {}}
      />,
    );

    const row = screen.getByText("T_FLAME").closest("button");
    const icon = row?.querySelector(".results__icon");
    const image = icon?.querySelector<HTMLImageElement>("img");
    expect(image).not.toBeNull();

    fireEvent.error(image as HTMLImageElement);

    expect(icon).toHaveTextContent("F");
    expect(icon?.querySelector("img")).toBeNull();

    rerender(
      <SearchResults
        hits={hits}
        query="flame"
        onSelectTalent={() => {}}
        onSelectCategory={() => {}}
      />,
    );

    expect(icon).toHaveTextContent("F");
    expect(icon?.querySelector("img")).toBeNull();
  });

  it("falls back to an initial tile when a talent has no image", () => {
    const hits = [fakeTalentHit("T_FLAME", "spell/fire", "fire", 500)];

    render(
      <SearchResults
        hits={hits}
        query="flame"
        onSelectTalent={() => {}}
        onSelectCategory={() => {}}
      />,
    );

    const row = screen.getByText("T_FLAME").closest("button");
    const icon = row?.querySelector(".results__icon");
    expect(icon).toHaveTextContent("F");
    expect(icon?.querySelector("img")).toBeNull();
  });

  it("shows an empty state for a query with no hits", () => {
    render(
      <SearchResults
        hits={[]}
        query="zzzz"
        onSelectTalent={() => {}}
        onSelectCategory={() => {}}
      />,
    );

    expect(screen.getByText(/No talents or categories match/)).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("announces loading in the result count", () => {
    const hits = [fakeTalentHit("T_FLAME", "spell/fire", "fire", 500)];

    render(
      <SearchResults
        hits={hits}
        query="flame"
        loading
        onSelectTalent={() => {}}
        onSelectCategory={() => {}}
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent("Searching…");
  });
});
