/**
 * Search screen: preset browsing, fuzzy results, and the shared detail panel.
 *
 * Preset mode loads category bundles and never posts a character snapshot.
 * Character mode adds scope filtering and renders descriptions with the latest
 * snapshot context.
 */

import { useEffect, useId, useMemo, useRef, useState } from "react";

import { useBuilderState } from "../builder-state";
import { useHashLocation } from "../router";
import { CategoryBrowser } from "../../features/search/browse";
import { TalentDetailPanel, type DetailTalent } from "../../features/search/detail";
import {
  SearchScopeControls,
  buildSearchAvailability,
  categoryMatchesScope,
  talentMatchesScope,
  useSearchScope,
} from "../../features/search/filters";
import type { SearchHit } from "../../features/search/index/types";
import { SearchResults } from "../../features/search/results";
import { postTalent } from "../../lib/api";
import type { Catalog, CharacterDoc, Snapshot } from "../../lib/types";

function categoryName(catalog: Catalog | null, categoryId: string): string {
  return (
    catalog?.categories.find((category) => category.id === categoryId)?.name ??
    categoryId
  );
}

function detailFromPreset(
  catalog: Catalog | null,
  hit: SearchHit,
  talent: {
    id: string;
    name: string;
    description: string;
    points: number;
    rawLevel: number;
    effectiveLevel: number;
    mastery: number;
    image?: string;
    warnings?: string[];
  },
): DetailTalent {
  return {
    id: talent.id,
    name: talent.name,
    categoryId: hit.categoryId,
    categoryName: categoryName(catalog, hit.categoryId),
    description: talent.description,
    tier: catalog?.talents.find((entry) => entry.id === talent.id)?.tier,
    points: talent.points,
    image: talent.image,
    warnings: talent.warnings,
  };
}

async function loadPresetDetail(
  loadCategory: ReturnType<typeof useBuilderState>["loadPresetCategory"],
  context: ReturnType<typeof useBuilderState>["presetContext"],
  catalog: Catalog | null,
  hit: SearchHit,
): Promise<DetailTalent | null> {
  const result = await loadCategory(context, hit.categoryId);
  if (result.status !== "ready") return null;
  const talent = result.data.talents.find((entry) => entry.id === hit.id);
  return talent ? detailFromPreset(catalog, hit, talent) : null;
}

async function loadCharacterDetail(
  catalog: Catalog | null,
  doc: CharacterDoc,
  snapshot: Snapshot,
  hit: SearchHit,
): Promise<DetailTalent | null> {
  const category = catalog?.categories.find(
    (entry) => entry.id === hit.categoryId,
  );
  const known = snapshot.known.categories[hit.categoryId];
  const mastery =
    doc.overrides.mastery[hit.categoryId] ??
    known?.mastery ??
    category?.commonMasteries[0] ??
    1;
  const raw = snapshot.known.talents[hit.id] ?? 0;
  const effective = snapshot.effectiveLevels[hit.id] ?? raw * mastery;
  try {
    const result = await postTalent(hit.id, {
      player: snapshot.context.player,
      derived: snapshot.context.derived,
      mastery,
      raw_level: raw,
      effective_level: effective,
    });
    return {
      id: result.id,
      name: result.name,
      categoryId: hit.categoryId,
      categoryName: hit.categoryName,
      description: result.description,
      tier: catalog?.talents.find((entry) => entry.id === hit.id)?.tier,
      points: catalog?.talents.find((entry) => entry.id === hit.id)?.points,
      warnings: result.warnings,
    };
  } catch {
    return null;
  }
}

function filterCatalogForScope(
  catalog: Catalog,
  availability: ReturnType<typeof buildSearchAvailability>,
): Catalog {
  if (availability.scope === "all") return catalog;
  const categories = catalog.categories.filter((category) =>
    categoryMatchesScope(availability, category.id),
  );
  const categoryIds = new Set(categories.map((category) => category.id));
  return {
    ...catalog,
    categories,
    talents: catalog.talents.filter((talent) =>
      categoryIds.has(talent.categoryId) &&
      talentMatchesScope(availability, talent),
    ),
  };
}

export function SearchScreen() {
  const {
    catalog,
    catalogState,
    presetIndex,
    presetState,
    presetContext,
    loadPresetCategory,
    character,
    snapshot,
    fuzzyIndex,
    settings,
  } = useBuilderState();
  const { scope, setScope, reset } = useSearchScope(character.doc, {
    defaultScope: settings.defaultSearchScope,
  });
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<SearchHit | null>(null);
  const [detail, setDetail] = useState<DetailTalent | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const location = useHashLocation();

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "/" || event.defaultPrevented) return;
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      event.preventDefault();
      inputRef.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const availability = useMemo(
    () => (catalog ? buildSearchAvailability(catalog, character.doc, scope) : null),
    [catalog, character.doc, scope],
  );
  const visibleCatalog = useMemo(
    () => (catalog && availability ? filterCatalogForScope(catalog, availability) : catalog),
    [catalog, availability],
  );
  const visibleIndex = useMemo(() => {
    if (!presetIndex || !availability) return presetIndex;
    return {
      ...presetIndex,
      categories: presetIndex.categories.filter((category) =>
        categoryMatchesScope(availability, category.id),
      ),
    };
  }, [presetIndex, availability]);

  const hits = useMemo(() => {
    if (!fuzzyIndex || !query.trim() || !availability) return [];
    return fuzzyIndex
      .search(query, { limit: 150 })
      .filter((hit) =>
        hit.kind === "category"
          ? categoryMatchesScope(availability, hit.categoryId)
          : talentMatchesScope(availability, hit),
      );
  }, [fuzzyIndex, query, availability]);

  const openTalent = (hit: SearchHit) => {
    setSelected(hit);
    setDetail(null);
    setDetailError(null);
  };

  useEffect(() => {
    if (!selected || !catalog) return undefined;
    let cancelled = false;
    setDetailLoading(true);
    setDetailError(null);

    void (async () => {
      try {
        const preset = await loadPresetDetail(
          loadPresetCategory,
          presetContext,
          catalog,
          selected,
        );
        if (cancelled) return;
        if (preset) setDetail(preset);
        if (character.doc && snapshot) {
          const characterDetail = await loadCharacterDetail(
            catalog,
            character.doc,
            snapshot,
            selected,
          );
          if (cancelled) return;
          if (characterDetail) setDetail(characterDetail);
        }
        if (!preset && !character.doc) setDetailError("No description available.");
      } catch {
        if (!cancelled) setDetailError("Could not load this description.");
      } finally {
        if (!cancelled) setDetailLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [
    selected,
    presetContext,
    catalog,
    character.doc,
    snapshot,
    loadPresetCategory,
  ]);

  useEffect(() => {
    const [kind, rawId] = location.segments;
    if (kind !== "talent" || !rawId || !catalog || !fuzzyIndex) return;
    const talentId = decodeURIComponent(rawId);
    const talent = catalog.talents.find((entry) => entry.id === talentId);
    if (!talent) return;
    const category = catalog.categories.find(
      (entry) => entry.id === talent.categoryId,
    );
    setQuery(talent.name);
    openTalent({
      kind: "talent",
      id: talent.id,
      label: talent.name,
      categoryId: talent.categoryId,
      categoryName: category?.name ?? talent.categoryId,
      score: 1,
      match: "exact",
      matchedField: "name",
    });
    // openTalent is intentionally not a dependency: this effect only reacts to
    // a new deep link or the first catalog load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.segments[0], location.segments[1], catalog, fuzzyIndex]);

  const openCategory = (categoryId: string) => {
    setQuery("");
    setSelected(null);
    setDetail(null);
    const url = new URL(window.location.href);
    url.hash = `#/search/category/${categoryId}`;
    window.history.replaceState(null, "", url);
  };

  const commonMasteries = useMemo(() => {
    if (!selected || !catalog) return [1];
    return (
      catalog.categories.find((category) => category.id === selected.categoryId)
        ?.commonMasteries ?? [1]
    );
  }, [catalog, selected]);

  return (
    <section className="screen search-screen" aria-labelledby="search-title">
      <header className="screen__header search-screen__header">
        <div>
          <h1 id="search-title" className="screen__title">
            Search
          </h1>
          <p className="screen__summary">
            {character.doc
              ? `Filtering talents for ${character.doc.name || "this character"}.`
              : "Preset mode is usable without a character; Adept only changes the cached bundle."}
          </p>
        </div>
        <label className="search-screen__query" htmlFor={inputId}>
          <span>Find a talent or category</span>
          <input
            id={inputId}
            ref={inputRef}
            type="search"
            value={query}
            placeholder="Try fire, T_FLAME, or spell/fire"
            autoComplete="off"
            onChange={(event) => {
              setQuery(event.currentTarget.value);
              setSelected(null);
              setDetail(null);
            }}
          />
        </label>
      </header>

      <SearchScopeControls
        character={character.doc}
        scope={scope}
        onChange={setScope}
        onReset={reset}
      />

      {catalogState.loading ? (
        <p className="screen__status" role="status">
          Loading catalog...
        </p>
      ) : null}
      {catalogState.error ? (
        <p className="screen__error" role="alert">
          Catalog unavailable: {catalogState.error}
        </p>
      ) : null}

      {catalog && visibleCatalog ? (
        <div className="search-screen__body" data-has-detail={Boolean(query.trim())}>
          <div className="search-screen__results">
            {query.trim() ? (
              <SearchResults
                hits={hits}
                query={query}
                groupThreshold={settings.groupThreshold}
                activeTalentId={selected?.id ?? null}
                onSelectTalent={(hit) => void openTalent(hit)}
                onSelectCategory={openCategory}
              />
            ) : presetIndex && visibleIndex && visibleCatalog.categories.length > 0 ? (
              <CategoryBrowser
                catalog={visibleCatalog}
                index={visibleIndex}
                context={presetContext}
                loadCategory={loadPresetCategory}
                viewportHeight={640}
                onSelectTalent={(talentId, categoryId) => {
                  const category = visibleCatalog.categories.find(
                    (entry) => entry.id === categoryId,
                  );
                  const talent = visibleCatalog.talents.find(
                    (entry) => entry.id === talentId,
                  );
                  if (!category || !talent) return;
                  setQuery(talent.name);
                  openTalent({
                    kind: "talent",
                    id: talent.id,
                    label: talent.name,
                    categoryId,
                    categoryName: category.name,
                    score: 1,
                    match: "exact",
                    matchedField: "name",
                  });
                }}
              />
            ) : presetState.loading ? (
              <p className="screen__status" role="status">
                Loading preset categories...
              </p>
            ) : (
              <p className="screen__error" role="alert">
                {presetState.error ?? "No preset categories available."}
              </p>
            )}
          </div>

          {query.trim() ? (
            <div className="search-screen__detail">
              <TalentDetailPanel
                talent={detail}
                hoverDelayMs={settings.hoverDelayMs}
                commonMasteries={commonMasteries}
                loading={detailLoading}
                error={detailError}
                onCopyLink={(talentId) => {
                  window.location.hash = `#/talent/${encodeURIComponent(talentId)}`;
                }}
              />
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
