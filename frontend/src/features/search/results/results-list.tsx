/**
 * Fuzzy search results for the Search screen.
 *
 * The fuzzy index (T1.7) ranks the hits; this component only renders them.
 * Categories with few matches stay grouped; a broad result set becomes a flat,
 * score-ordered list (plan §6.2, `grouping.ts`). Every row is a real button, so
 * keyboard focus previews a talent just like hover does. Touch stays tap-only:
 * selecting a talent is still an explicit click.
 */

import { useEffect, useId, useState } from "react";

import { staticImageUrl } from "../../../lib/assets";
import type { SearchHit } from "../index/types";
import { GROUP_THRESHOLD, groupSearchHits } from "./grouping";
import "./results.css";

/** A hit may carry the catalog image file name used by the talent icon. */
export type SearchResultHit = SearchHit & { image?: string };

/** Catalog images are bare file names; icons are served under /images/talents. */
export function talentImageUrl(image: string): string {
  return staticImageUrl(`/images/talents/${image}`);
}

export interface TalentIconProps {
  /** Catalog image file name; absent while a hit is still being enriched. */
  image?: string;
  /** Talent name used for the one-letter fallback tile. */
  name: string;
  className?: string;
}

/**
 * Talent icon shared by result rows and the detail header.
 *
 * A hit can lose its catalog `image` on a later render while the row stays
 * mounted, so the last non-empty image is retained. An image that fails is
 * replaced by the initial tile for that source and is never retried, which
 * stops a missing icon from flashing between the image and the fallback.
 */
export function TalentIcon({ image, name, className }: TalentIconProps) {
  const [retainedImage, setRetainedImage] = useState(image);
  const [failedImage, setFailedImage] = useState<string | null>(null);

  useEffect(() => {
    if (image) setRetainedImage(image);
  }, [image]);

  const source = image || retainedImage;
  const initial = name.charAt(0).toUpperCase();

  return (
    <span className={className} aria-hidden="true">
      {source && source !== failedImage ? (
        <img
          src={talentImageUrl(source)}
          alt=""
          loading="lazy"
          onError={() => setFailedImage(source)}
        />
      ) : (
        initial
      )}
    </span>
  );
}

export interface SearchResultsProps {
  /** Hits from `FuzzySearchIndex.search()` or the fuzzy worker. */
  hits: SearchResultHit[];
  /** Echoed query, used in the count and empty state. */
  query?: string;
  /** Category grouping threshold; defaults to eight. */
  groupThreshold?: number;
  /** Talent currently open in the detail panel. */
  activeTalentId?: string | null;
  loading?: boolean;
  onSelectTalent: (hit: SearchHit) => void;
  /** Hover/focus preview. `null` means the pointer or focus left a result. */
  onHoverTalent?: (hit: SearchHit | null) => void;
  /** Navigate Browse (or the active view) to a category. */
  onSelectCategory: (categoryId: string) => void;
}

function matchBadge(hit: SearchHit) {
  if (hit.match !== "fuzzy") return null;
  const typoCount = hit.distance !== undefined ? ` · ${hit.distance}` : "";
  return (
    <span className="results__badge" title="Fuzzy match">
      typo{typoCount}
    </span>
  );
}

function ResultRow({
  hit,
  active,
  showCategoryLink,
  onSelectTalent,
  onHoverTalent,
  onSelectCategory,
}: {
  hit: SearchResultHit;
  active: boolean;
  showCategoryLink: boolean;
  onSelectTalent: (hit: SearchHit) => void;
  onHoverTalent?: (hit: SearchHit | null) => void;
  onSelectCategory: (categoryId: string) => void;
}) {
  return (
    <li className="results__row" data-active={active || undefined}>
      <button
        type="button"
        className="results__row-main"
        aria-current={active ? "true" : undefined}
        onClick={() => onSelectTalent(hit)}
        onMouseEnter={() => onHoverTalent?.(hit)}
        onMouseLeave={() => onHoverTalent?.(null)}
        onFocus={() => onHoverTalent?.(hit)}
        onBlur={() => onHoverTalent?.(null)}
      >
        <TalentIcon
          className="results__icon"
          image={hit.image}
          name={hit.label}
        />
        <span className="results__label">{hit.label}</span>
        <span className="results__meta">
          {showCategoryLink ? (
            <span className="results__meta-category">{hit.categoryName}</span>
          ) : null}
          <span className="results__meta-id">{hit.id}</span>
        </span>
        {matchBadge(hit)}
      </button>
      {showCategoryLink ? (
        <button
          type="button"
          className="results__row-category"
          aria-label={`Open category ${hit.categoryName}`}
          onClick={() => onSelectCategory(hit.categoryId)}
        >
          {hit.categoryName}
        </button>
      ) : null}
    </li>
  );
}

function ResultList({
  hits,
  activeTalentId,
  showCategoryLink,
  onSelectTalent,
  onHoverTalent,
  onSelectCategory,
}: {
  hits: SearchHit[];
  activeTalentId?: string | null;
  showCategoryLink: boolean;
  onSelectTalent: (hit: SearchHit) => void;
  onHoverTalent?: (hit: SearchHit | null) => void;
  onSelectCategory: (categoryId: string) => void;
}) {
  return (
    <ul className="results__list" role="list">
      {hits.map((hit) => (
        <ResultRow
          key={`${hit.kind}:${hit.id}`}
          hit={hit}
          active={hit.id === activeTalentId}
          showCategoryLink={showCategoryLink}
          onSelectTalent={onSelectTalent}
          onHoverTalent={onHoverTalent}
          onSelectCategory={onSelectCategory}
        />
      ))}
    </ul>
  );
}

export function SearchResults({
  hits,
  query,
  groupThreshold = GROUP_THRESHOLD,
  activeTalentId,
  loading = false,
  onSelectTalent,
  onHoverTalent,
  onSelectCategory,
}: SearchResultsProps) {
  const headingId = useId();
  const grouped = groupSearchHits(hits, groupThreshold);
  const total = hits.length;
  const trimmedQuery = query?.trim() ?? "";

  return (
    <section className="results" aria-labelledby={headingId}>
      <header className="results__header">
        <h2 id={headingId} className="results__title">
          Results
        </h2>
        <p className="results__count" role="status">
          {loading
            ? "Searching…"
            : `${total} result${total === 1 ? "" : "s"}${
                trimmedQuery ? ` for “${trimmedQuery}”` : ""
              }`}
        </p>
      </header>

      {!loading && total === 0 ? (
        <p className="results__empty">
          {trimmedQuery
            ? `No talents or categories match “${trimmedQuery}”. Check the spelling or browse categories instead.`
            : "Type a talent, talent ID, or category name to search."}
        </p>
      ) : null}

      {grouped.categoryHits.length > 0 ? (
        <nav className="results__category-nav" aria-label="Matching categories">
          <h3 className="results__section-title">Categories</h3>
          <ul className="results__category-list" role="list">
            {grouped.categoryHits.map((hit) => (
              <li key={`category:${hit.id}`}>
                <button
                  type="button"
                  className="results__category"
                  aria-label={`Open category ${hit.label}`}
                  onClick={() => onSelectCategory(hit.id)}
                >
                  <span className="results__category-name">{hit.label}</span>
                  <span className="results__category-path">{hit.categoryId}</span>
                  {matchBadge(hit)}
                </button>
              </li>
            ))}
          </ul>
        </nav>
      ) : null}

      {grouped.talentCount > 0 && grouped.mode === "grouped" ? (
        <div className="results__groups">
          {grouped.groups.map((group, index) => {
            const groupHeadingId = `${headingId}-group-${index}`;
            return (
              <section
                key={group.categoryId}
                className="results__group"
                aria-labelledby={groupHeadingId}
              >
                <header className="results__group-header">
                  <h3 id={groupHeadingId} className="results__group-title">
                    {group.categoryName}
                  </h3>
                  <span className="results__group-count">
                    {group.hits.length} talent{group.hits.length === 1 ? "" : "s"}
                  </span>
                  <button
                    type="button"
                    className="results__group-open"
                    aria-label={`Open category ${group.categoryName}`}
                    onClick={() => onSelectCategory(group.categoryId)}
                  >
                    Open category
                  </button>
                </header>
                <ResultList
                  hits={group.hits}
                  activeTalentId={activeTalentId}
                  showCategoryLink={false}
                  onSelectTalent={onSelectTalent}
                  onHoverTalent={onHoverTalent}
                  onSelectCategory={onSelectCategory}
                />
              </section>
            );
          })}
        </div>
      ) : null}

      {grouped.talentCount > 0 && grouped.mode === "flat" ? (
        <ResultList
          hits={grouped.flat}
          activeTalentId={activeTalentId}
          showCategoryLink
          onSelectTalent={onSelectTalent}
          onHoverTalent={onHoverTalent}
          onSelectCategory={onSelectCategory}
        />
      ) : null}
    </section>
  );
}
