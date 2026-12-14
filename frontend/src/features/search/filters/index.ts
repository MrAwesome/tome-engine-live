export {
  DEFAULT_SEARCH_SCOPE,
  PRESET_SEARCH_SCOPE,
  SEARCH_SCOPES,
  SEARCH_SCOPE_DESCRIPTIONS,
  SEARCH_SCOPE_LABELS,
  isSearchScope,
  resolveSearchScope,
  type SearchScope,
} from "./scope";
export {
  SOURCE_KIND_PRECEDENCE,
  buildSearchAvailability,
  categoryMatchesScope,
  filterCategoriesForScope,
  filterTalentsForScope,
  hasTalentDisplayName,
  preferredSourceKind,
  sourceKindRank,
  talentMatchesScope,
  type CategoryAvailability,
  type SearchAvailability,
} from "./availability";
export {
  SEARCH_SCOPE_STORAGE_KEY,
  getBrowserStorage,
  readRememberedScope,
  rememberScope,
  type ScopeStorage,
} from "./storage";
export { useSearchScope } from "./use-search-scope";
export type {
  SearchScopeController,
  UseSearchScopeOptions,
} from "./use-search-scope";
export { SearchScopeControls } from "./search-scope-controls";
export type { SearchScopeControlsProps } from "./search-scope-controls";
export { AdeptToggle } from "./adept-toggle";
export type { AdeptToggleProps } from "./adept-toggle";
