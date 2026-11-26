'use strict';

/* ------------------------------------------------------------------ *
 * Config and tiny helpers
 * ------------------------------------------------------------------ */

const API_BASE = '';
const DEFAULT_MASTERY = 1.3;
const DEFAULT_POINTS = 5;
const MAX_POINTS = 20;
const MAX_SEARCH_CATEGORIES = 8;
const MAX_SEARCH_TALENTS = 20;
// Several unrelated talent trees are all displayed as "other" (273 talents
// total), so grouping by display name creates one category too large to render
// in a single batch. Hide those trees until they can be grouped by type.
const HIDDEN_CATEGORY_NAMES = new Set(['other']);
const CHARACTERS_SETTING = 'hitdarod.charactersBase';
const SHOW_POINTS_SETTING = 'hitdarod.showPoints';
const ADEPT_SETTING = 'hitdarod.adept';

const STAT_KEYS = [
  ['str', 'Strength'],
  ['dex', 'Dexterity'],
  ['mag', 'Magic'],
  ['wil', 'Willpower'],
  ['cun', 'Cunning'],
  ['con', 'Constitution'],
  ['lck', 'Luck'],
];

const DAMAGE_KEYS = [
  'all', 'PHYSICAL', 'ARCANE', 'FIRE', 'COLD', 'LIGHTNING',
  'ACID', 'NATURE', 'BLIGHT', 'LIGHT', 'DARKNESS', 'MIND', 'TEMPORAL',
];

const DAMAGE_LABELS = {
  all: 'All',
  PHYSICAL: 'Physical',
  ARCANE: 'Arcane',
  FIRE: 'Fire',
  COLD: 'Cold',
  LIGHTNING: 'Lightning',
  ACID: 'Acid',
  NATURE: 'Nature',
  BLIGHT: 'Blight',
  LIGHT: 'Light',
  DARKNESS: 'Darkness',
  MIND: 'Mind',
  TEMPORAL: 'Temporal',
};

const RESOURCE_FIELDS = [
  ['mana', 'Mana'], ['max_mana', 'Max mana'],
  ['stamina', 'Stamina'], ['max_stamina', 'Max stamina'],
  ['equilibrium', 'Equilibrium'], ['max_equilibrium', 'Max equilibrium'],
  ['vim', 'Vim'], ['max_vim', 'Max vim'],
  ['positive', 'Positive'], ['max_positive', 'Max positive'],
  ['negative', 'Negative'], ['max_negative', 'Max negative'],
  ['hate', 'Hate'], ['max_hate', 'Max hate'],
  ['paradox', 'Paradox'], ['max_paradox', 'Max paradox'],
  ['psi', 'Psi'], ['max_psi', 'Max psi'],
  ['feedback', 'Feedback'], ['max_feedback', 'Max feedback'],
  ['insanity', 'Insanity'], ['max_insanity', 'Max insanity'],
  ['steam', 'Steam'], ['max_steam', 'Max steam'],
  ['soul', 'Soul'], ['max_soul', 'Max soul'],
  ['air', 'Air'], ['max_air', 'Max air'],
  ['fortress_energy', 'Fortress energy'], ['max_fortress_energy', 'Max fortress energy'],
];

// The derived schema supports the common resources but not air/fortress.
const DERIVED_RESOURCE_FIELDS = RESOURCE_FIELDS.filter(([key]) => (
  key !== 'air' && key !== 'max_air'
  && key !== 'fortress_energy' && key !== 'max_fortress_energy'
));

const PLAYER_ADVANCED_GROUPS = [
  {
    id: 'stats',
    label: 'Primary stats',
    open: true,
    fields: STAT_KEYS.map(([key, label]) => ['stats.' + key, label]),
  },
  {
    id: 'inc-stats',
    label: 'Incremental stats',
    fields: STAT_KEYS.map(([key, label]) => ['inc_stats.' + key, label]),
  },
  {
    id: 'character',
    label: 'Character',
    open: true,
    fields: [
      ['level', 'Level'], ['size_category', 'Size category'], ['rank', 'Rank'],
      ['life', 'Life'], ['max_life', 'Max life'], ['life_regen', 'Life regen'],
      ['healing_factor', 'Healing factor'], ['healing_factor_max', 'Max healing factor'],
      ['global_speed', 'Global speed'], ['movement_speed', 'Movement speed'],
      ['forbid_arcane', 'Forbid arcane', 'checkbox'],
      ['type', 'Actor type', 'text'], ['subtype', 'Actor subtype', 'text'],
    ],
  },
  {
    id: 'combat',
    label: 'Raw combat fields',
    fields: [
      ['combat_physspeed', 'Phys speed'], ['combat_spellspeed', 'Spell speed'],
      ['combat_mindspeed', 'Mind speed'], ['combat_physcrit', 'Phys crit bonus'],
      ['combat_spellcrit', 'Spell crit bonus'], ['combat_mindcrit', 'Mind crit bonus'],
      ['combat_atk', 'Accuracy'], ['combat_atk_ranged', 'Ranged accuracy'],
      ['combat_apr', 'Armour penetration'], ['combat_dam', 'Damage'],
      ['combat_damrange', 'Damage range'], ['combat_def', 'Defense'],
      ['combat_def_ranged', 'Ranged defense'], ['combat_armor', 'Armour'],
      ['combat_armor_hardiness', 'Armour hardiness'],
      ['combat_physresist', 'Phys save bonus'], ['combat_spellresist', 'Spell save bonus'],
      ['combat_mentalresist', 'Mental save bonus'],
      ['combat_spellpower', 'Spellpower bonus'], ['combat_mindpower', 'Mindpower bonus'],
      ['combat_generic_power', 'Generic power'], ['combat_generic_crit', 'Generic crit'],
      ['combat_spell_friendlyfire', 'Spell friendly fire'],
      ['combat_crit_reduction', 'Crit reduction'], ['fatigue', 'Fatigue'],
      ['min_fatigue', 'Min fatigue'],
      ['spell_cooldown_reduction', 'Spell cooldown reduction'],
    ],
  },
  {
    id: 'resources',
    label: 'Resources',
    fields: RESOURCE_FIELDS,
  },
  {
    id: 'vision',
    label: 'Vision and stealth',
    fields: [
      ['sight', 'Sight'], ['lite', 'Lite'], ['infravision', 'Infravision'],
      ['stealth', 'Stealth'], ['see_stealth', 'See stealth'],
      ['invisible', 'Invisible'], ['see_invisible', 'See invisible'],
      ['esp_range', 'ESP range'],
    ],
  },
  {
    id: 'descriptor',
    label: 'Descriptor',
    open: true,
    fields: [
      ['descriptor.subclass', 'Class', 'text'],
      ['descriptor.subrace', 'Race', 'text'],
      ['descriptor.class_evolution', 'Class evolution', 'text'],
      ['descriptor.world', 'World', 'text'],
      ['descriptor.difficulty', 'Difficulty', 'text'],
      ['descriptor.permadeath', 'Permadeath', 'text'],
      ['descriptor.sex', 'Sex', 'text'],
    ],
  },
  {
    id: 'damage',
    label: 'Player damage tables',
    damage: [
      ['resists', 'Resists'],
      ['resists_cap', 'Resist caps'],
      ['resists_pen', 'Resist penetration'],
      ['inc_damage', 'Damage increase'],
      ['damage_affinity', 'Damage affinity'],
      ['flat_damage_armor', 'Flat damage armour'],
    ],
  },
];

const DERIVED_ADVANCED_GROUPS = [
  {
    id: 'powers',
    label: 'Final powers',
    open: true,
    fields: [
      ['physicalpower', 'Physical power'], ['spellpower', 'Spell power'],
      ['mindpower', 'Mind power'], ['steampower', 'Steam power'],
    ],
  },
  {
    id: 'offense',
    label: 'Offense',
    fields: [
      ['attack', 'Accuracy'], ['attack_ranged', 'Ranged accuracy'],
      ['physical_crit', 'Physical crit'], ['spell_crit', 'Spell crit'],
      ['mind_crit', 'Mind crit'],
    ],
  },
  {
    id: 'defense',
    label: 'Defense',
    fields: [
      ['armor', 'Armour'], ['armor_hardiness', 'Armour hardiness'],
      ['defense', 'Defense'], ['ranged_defense', 'Ranged defense'],
      ['fatigue', 'Fatigue'], ['shield_block', 'Shield block'],
      ['physical_save', 'Physical save'], ['spell_save', 'Spell save'],
      ['mental_save', 'Mental save'],
    ],
  },
  {
    id: 'resources',
    label: 'Final resources',
    fields: DERIVED_RESOURCE_FIELDS,
  },
  {
    id: 'damage',
    label: 'Derived damage tables',
    damage: [
      ['resists', 'Resists'],
      ['resist_pen', 'Resist penetration'],
      ['damage_increase', 'Damage increase'],
      ['damage_affinity', 'Damage affinity'],
    ],
  },
];

function byId(id) {
  return document.getElementById(id);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function clone(value) {
  if (value === undefined) return undefined;
  return JSON.parse(JSON.stringify(value));
}

function getPath(object, path) {
  return path.split('.').reduce((current, key) => (
    current && typeof current === 'object' ? current[key] : undefined
  ), object);
}

function setPath(object, path, value) {
  const keys = path.split('.');
  let target = object;
  for (let index = 0; index < keys.length - 1; index += 1) {
    const key = keys[index];
    if (!target[key] || typeof target[key] !== 'object' || Array.isArray(target[key])) {
      target[key] = {};
    }
    target = target[key];
  }
  target[keys[keys.length - 1]] = value;
}

function deletePath(object, path) {
  const keys = path.split('.');
  let target = object;
  const parents = [];
  for (let index = 0; index < keys.length - 1; index += 1) {
    const key = keys[index];
    if (!target[key] || typeof target[key] !== 'object') return;
    parents.push([target, key]);
    target = target[key];
  }
  delete target[keys[keys.length - 1]];
  for (let index = parents.length - 1; index >= 0; index -= 1) {
    const [parent, key] = parents[index];
    if (parent[key] && Object.keys(parent[key]).length === 0) delete parent[key];
  }
}

function formatNumber(value) {
  if (!Number.isFinite(value)) return '';
  if (Number.isInteger(value)) return String(value);
  return String(Math.round(value * 100) / 100);
}

function formatMeta(value) {
  if (value === null || value === undefined || value === '') return '';
  return String(value);
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function highlightText(text, query) {
  const safe = escapeHtml(text);
  if (!query) return safe;
  const lower = text.toLowerCase();
  const q = query.toLowerCase();
  const at = lower.indexOf(q);
  if (at < 0) return safe;
  return escapeHtml(text.slice(0, at))
    + '<mark>' + escapeHtml(text.slice(at, at + q.length)) + '</mark>'
    + escapeHtml(text.slice(at + q.length));
}

function debounce(fn, delay) {
  let timer = 0;
  const wrapped = (...args) => {
    window.clearTimeout(timer);
    timer = window.setTimeout(() => fn(...args), delay);
  };
  wrapped.flush = (...args) => {
    window.clearTimeout(timer);
    fn(...args);
  };
  return wrapped;
}

function defaultCharactersBase() {
  // The main service proxies /players/... to the te4.org listing, so the
  // same origin works locally and through Codespaces/port forwarding.
  return '';
}

function normaliseBase(value) {
  return value.trim().replace(/\/+$/, '');
}

function storageGet(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function storageSet(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Storage can be unavailable in private or restricted browser contexts.
  }
}

/* ------------------------------------------------------------------ *
 * State
 * ------------------------------------------------------------------ */

const state = {
  context: { player: {}, derived: {} },
  vault: null,
  vaultListing: null,
  vaultTalentsById: new Map(),
  vaultTalentsByName: new Map(),
  vaultTalentsByCategory: new Map(),
  vaultCategories: new Map(),
  index: [],
  categories: [],
  categoryMap: new Map(),
  indexReady: false,
  view: null,
  searchItems: [],
  searchActive: -1,
  charactersBase: normaliseBase(storageGet(CHARACTERS_SETTING) || defaultCharactersBase()),
  showPoints: storageGet(SHOW_POINTS_SETTING) !== 'false',
  adept: storageGet(ADEPT_SETTING) === 'true',
  requestSerial: 0,
  vaultRequestSerial: 0,
  userRequestSerial: 0,
};

const elements = {
  health: byId('health'),
  healthText: byId('health-text'),
  tabs: Array.from(document.querySelectorAll('.segment')),
  panes: {
    vault: byId('pane-vault'),
    user: byId('pane-user'),
  },
  vaultUrl: byId('vault-url'),
  vaultLoad: byId('vault-load'),
  username: byId('username'),
  userLoad: byId('user-load'),
  characterList: byId('character-list'),
  characterStatus: byId('character-status'),
  characterSummary: byId('character-summary'),
  characterName: byId('character-name'),
  characterLevel: byId('character-level'),
  characterMeta: byId('character-meta'),
  characterAddons: byId('character-addons'),
  warnings: byId('warnings'),
  warningCount: byId('warning-count'),
  warningList: byId('warning-list'),
  powerPhysical: byId('power-physical'),
  powerSpell: byId('power-spell'),
  powerMind: byId('power-mind'),
  advanced: byId('advanced'),
  advancedFields: byId('advanced-fields'),
  clearContext: byId('clear-context'),
  clearCharacter: byId('clear-character'),
  charactersBase: byId('characters-base'),
  saveSettings: byId('save-settings'),
  search: byId('talent-search'),
  searchResults: byId('search-results'),
  searchHint: byId('search-hint'),
  searchWrap: document.querySelector('.search-wrap'),
  results: byId('results'),
};

elements.charactersBase.value = state.charactersBase;

/* ------------------------------------------------------------------ *
 * HTTP
 * ------------------------------------------------------------------ */

async function apiFetch(path, options = {}) {
  const response = await fetch(API_BASE + path, options);
  const text = await response.text();
  let data;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { error: text.slice(0, 500) || `HTTP ${response.status}` };
  }
  if (!response.ok) {
    const error = new Error(data.error || `HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return data;
}

async function loadHealth() {
  try {
    const data = await apiFetch('/health');
    elements.health.classList.remove('is-bad');
    elements.health.classList.add('is-ok');
    const parts = [];
    if (data.version) parts.push('ToME ' + data.version);
    if (Number.isFinite(data.talents)) parts.push(data.talents.toLocaleString() + ' talents');
    elements.healthText.textContent = parts.join(' · ') || 'Backend online';
  } catch {
    elements.health.classList.remove('is-ok');
    elements.health.classList.add('is-bad');
    elements.healthText.textContent = 'Backend unavailable';
  }
}

/* ------------------------------------------------------------------ *
 * Character loading
 * ------------------------------------------------------------------ */

function setStatus(message, kind = '') {
  elements.characterStatus.className = 'status-line' + (kind ? ' is-' + kind : '');
  elements.characterStatus.textContent = message || '';
}

function setBusy(button, busy, label) {
  if (busy) {
    if (!button.dataset.originalText) button.dataset.originalText = button.textContent;
    button.textContent = label || 'Loading...';
    button.disabled = true;
  } else {
    button.textContent = button.dataset.originalText || button.textContent;
    button.disabled = false;
  }
}

function switchPane(name) {
  for (const tab of elements.tabs) {
    const active = tab.dataset.pane === name;
    tab.classList.toggle('is-active', active);
    tab.setAttribute('aria-selected', active ? 'true' : 'false');
  }
  for (const [key, pane] of Object.entries(elements.panes)) {
    pane.hidden = key !== name;
  }
}

function renderCharacterSummary() {
  const vault = state.vault;
  if (!vault) {
    elements.characterSummary.hidden = true;
    elements.warnings.hidden = true;
    return;
  }

  const character = vault.character || {};
  const listing = state.vaultListing;
  const name = listing?.character_name || [character.race, character.class].filter(Boolean).join(' ') || 'Vault character';
  elements.characterName.textContent = name;
  elements.characterLevel.textContent = character.level ? 'Level ' + character.level : 'Character';
  elements.characterSummary.hidden = false;

  elements.characterMeta.replaceChildren();
  const meta = [
    ['Class', character.class],
    ['Race', character.race],
    ['Campaign', character.campaign],
    ['Difficulty', character.difficulty],
    ['Mode', character.mode],
    ['Game', character.game_version || character.game],
  ];
  for (const [label, value] of meta) {
    if (!value) continue;
    const item = el('span', 'meta-item');
    item.append(el('span', '', label + ':'), document.createTextNode(formatMeta(value)));
    elements.characterMeta.append(item);
  }

  const addons = Array.isArray(vault.addons) ? vault.addons : [];
  elements.characterAddons.hidden = addons.length === 0;
  if (addons.length) {
    const title = el('strong', '', `Addons (${addons.length}): `);
    elements.characterAddons.replaceChildren(title, document.createTextNode(addons.join(' · ')));
  }

  const warnings = Array.isArray(vault.warnings) ? vault.warnings : [];
  elements.warnings.hidden = warnings.length === 0;
  elements.warningCount.textContent = String(warnings.length);
  elements.warningList.replaceChildren(...warnings.map((warning) => el('li', '', warning)));
}

function resetViewToDefaults() {
  if (!state.view) return;
  openCategory(state.view.categoryName, state.view.selectedTalentId, { keepAtTop: true });
}

function ingestVault(vault) {
  state.vault = vault;
  state.context = {
    player: clone(vault.player) || {},
    derived: clone(vault.derived) || {},
  };

  state.vaultTalentsById = new Map();
  state.vaultTalentsByName = new Map();
  state.vaultTalentsByCategory = new Map();
  state.vaultCategories = new Map();

  const categories = Array.isArray(vault.talent_categories) ? vault.talent_categories : [];
  for (const category of categories) {
    if (category && category.name) {
      state.vaultCategories.set(category.name.toLowerCase(), category);
    }
  }

  const talents = Array.isArray(vault.talents) ? vault.talents : [];
  for (const talent of talents) {
    if (!talent) continue;
    if (talent.id) state.vaultTalentsById.set(String(talent.id).toUpperCase(), talent);
    if (talent.name) {
      state.vaultTalentsByName.set(String(talent.name).toLowerCase(), talent);
    }
    if (talent.category) {
      const key = talent.category.toLowerCase();
      if (!state.vaultTalentsByCategory.has(key)) state.vaultTalentsByCategory.set(key, []);
      state.vaultTalentsByCategory.get(key).push(talent);
    }
  }

  renderAdvancedFields();
  syncPowerInputs();
  renderCharacterSummary();
  renderViewHeaderIdentity();
}

async function loadVault(rawUrl, listing = null) {
  const url = String(rawUrl || '').trim();
  if (!url) {
    setStatus('Paste a character vault URL first.', 'error');
    return;
  }

  const serial = ++state.vaultRequestSerial;
  setBusy(elements.vaultLoad, true, 'Loading...');
  setStatus('Fetching and parsing vault entry...', '');

  try {
    const vault = await apiFetch('/vault', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    });
    if (serial !== state.vaultRequestSerial) return;
    state.vaultListing = listing;
    ingestVault(vault);
    setStatus('Vault character loaded.', 'ok');
    elements.vaultUrl.value = vault.url || url;
    autoOpenVaultCategory();
  } catch (error) {
    if (serial !== state.vaultRequestSerial) return;
    setStatus(error.message || 'Could not load vault character.', 'error');
  } finally {
    if (serial === state.vaultRequestSerial) setBusy(elements.vaultLoad, false);
  }
}

function autoOpenVaultCategory() {
  const talents = Array.isArray(state.vault?.talents) ? state.vault.talents : [];
  let chosen = talents.find((talent) => talent.category && Number(talent.raw_level) > 0);
  if (!chosen) chosen = talents.find((talent) => talent.category);
  if (!chosen) return;

  const category = findCategory(chosen.category);
  if (!category) return;
  openCategory(category.name, chosen.id || null);
}

async function loadUserCharacters() {
  const username = elements.username.value.trim();
  if (!username) {
    setStatus('Enter a te4.org username first.', 'error');
    return;
  }

  const serial = ++state.userRequestSerial;
  setBusy(elements.userLoad, true, 'Finding...');
  setStatus('Looking up ' + username + ' on te4.org...', '');
  elements.characterList.hidden = true;
  elements.characterList.replaceChildren();

  try {
    const data = await apiFetchAt(
      characterServiceUrl(
        '/players/' + encodeURIComponent(username) + '/characters?limit=20',
      ),
    );
    if (serial !== state.userRequestSerial) return;
    const characters = Array.isArray(data.characters) ? data.characters : [];
    if (!characters.length) {
      setStatus('That user has no recent characters.', '');
      return;
    }
    setStatus(characters.length + ' character(s) found. Pick one to load.', 'ok');
    renderCharacterList(characters);
  } catch (error) {
    if (serial !== state.userRequestSerial) return;
    const hint = error.status === 404
      ? 'User not found on te4.org.'
      : (error.message || 'Could not load the character list.');
    setStatus(hint, 'error');
  } finally {
    if (serial === state.userRequestSerial) setBusy(elements.userLoad, false);
  }
}

function characterServiceUrl(path) {
  return state.charactersBase ? state.charactersBase + path : path;
}

async function apiFetchAt(url) {
  let response;
  let text;
  try {
    response = await fetch(url);
    text = await response.text();
  } catch {
    const error = new Error(
      'Could not reach the character service. Leave the Connection field blank '
      + 'to use this server, or check that the separate service is running.',
    );
    error.status = 0;
    throw error;
  }
  let data;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { error: text.slice(0, 500) || `HTTP ${response.status}` };
  }
  if (!response.ok) {
    const error = new Error(data.error || `HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return data;
}

function renderCharacterList(characters) {
  elements.characterList.replaceChildren();
  elements.characterList.hidden = false;

  for (const character of characters) {
    const button = el('button', 'character-choice');
    button.type = 'button';
    if (character.is_dead) button.classList.add('is-dead');

    const text = el('span');
    text.append(el('span', 'character-choice-name', character.character_name || 'Unnamed character'));
    const meta = [character.last_updated, character.game].filter(Boolean).join(' · ');
    if (meta) text.append(el('span', 'character-choice-meta', meta));
    button.append(text);

    if (character.is_dead) button.append(el('span', 'dead-tag', 'dead'));
    button.addEventListener('click', () => {
      elements.vaultUrl.value = character.character_vault_link || '';
      loadVault(character.character_vault_link, character);
    });
    elements.characterList.append(button);
  }
}

function clearCharacter() {
  state.vaultRequestSerial += 1;
  state.userRequestSerial += 1;
  setBusy(elements.vaultLoad, false);
  setBusy(elements.userLoad, false);
  state.vault = null;
  state.vaultListing = null;
  state.vaultTalentsById.clear();
  state.vaultTalentsByName.clear();
  state.vaultTalentsByCategory.clear();
  state.vaultCategories.clear();
  state.context = { player: {}, derived: {} };
  elements.vaultUrl.value = '';
  elements.username.value = '';
  elements.characterList.hidden = true;
  elements.characterList.replaceChildren();
  setStatus('');
  renderCharacterSummary();
  renderAdvancedFields();
  syncPowerInputs();
  resetViewToDefaults();
}

/* ------------------------------------------------------------------ *
 * Context and advanced fields
 * ------------------------------------------------------------------ */

function contextValue(scope, path) {
  return getPath(state.context[scope], path);
}

function inputValueFor(scope, path) {
  const value = contextValue(scope, path);
  if (value === undefined || value === null) return '';
  return String(value);
}

function fieldFromDefinition(scope, definition) {
  const [path, label, kind = 'number'] = definition;
  const wrapper = el('label', 'field-control');
  wrapper.append(el('span', '', label));

  if (kind === 'checkbox') {
    wrapper.classList.add('is-checkbox');
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.checked = Boolean(contextValue(scope, path));
    input.dataset.scope = scope;
    input.dataset.path = path;
    input.dataset.kind = kind;
    wrapper.append(input);
    return wrapper;
  }

  const input = document.createElement('input');
  input.type = kind === 'text' ? 'text' : 'number';
  if (kind !== 'text') input.step = 'any';
  input.value = inputValueFor(scope, path);
  input.dataset.scope = scope;
  input.dataset.path = path;
  input.dataset.kind = kind;
  input.spellcheck = false;
  input.autocomplete = 'off';
  wrapper.append(input);
  return wrapper;
}

function damageTableGroup(scope, [table, label]) {
  const details = document.createElement('details');
  details.className = 'field-group';
  const summary = document.createElement('summary');
  summary.append(document.createTextNode(label));
  details.append(summary);

  const body = el('div', 'field-group-body is-wide');
  const grid = el('div', 'damage-grid');
  for (const key of DAMAGE_KEYS) {
    const path = table + '.' + key;
    const wrapper = el('label', 'field-control');
    wrapper.append(el('span', '', DAMAGE_LABELS[key] || key));
    const input = document.createElement('input');
    input.type = 'number';
    input.step = 'any';
    input.value = inputValueFor(scope, path);
    input.dataset.scope = scope;
    input.dataset.path = path;
    input.dataset.kind = 'number';
    wrapper.append(input);
    grid.append(wrapper);
  }
  body.append(grid);
  details.append(body);
  return details;
}

function buildAdvancedGroup(scope, group) {
  const details = document.createElement('details');
  details.className = 'field-group';
  if (group.open) details.open = true;

  const summary = document.createElement('summary');
  summary.append(document.createTextNode(group.label));
  details.append(summary);

  const body = el('div', 'field-group-body');
  if (group.damage) {
    body.classList.add('is-wide');
    for (const damageTable of group.damage) {
      body.append(damageTableGroup(scope, damageTable));
    }
  } else {
    for (const definition of group.fields || []) {
      body.append(fieldFromDefinition(scope, definition));
    }
  }
  details.append(body);
  return details;
}

function renderAdvancedFields() {
  elements.advancedFields.replaceChildren();
  const playerGroups = el('div', 'advanced-fields');
  playerGroups.append(el('div', 'muted', 'Player input fields'));
  for (const group of PLAYER_ADVANCED_GROUPS) {
    playerGroups.append(buildAdvancedGroup('player', group));
  }

  const derivedGroups = el('div', 'advanced-fields');
  derivedGroups.append(el('div', 'muted', 'Final derived overrides'));
  for (const group of DERIVED_ADVANCED_GROUPS) {
    derivedGroups.append(buildAdvancedGroup('derived', group));
  }

  elements.advancedFields.append(playerGroups, derivedGroups);
}

function syncPowerInputs() {
  for (const path of ['physicalpower', 'spellpower', 'mindpower']) {
    syncFieldInputs('derived', path);
  }
}

function syncFieldInputs(scope, path) {
  const selector = '[data-scope="' + scope + '"][data-path="' + CSS.escape(path) + '"]';
  for (const input of elements.advancedFields.querySelectorAll(selector)) {
    input.value = inputValueFor(scope, path);
  }
  for (const input of document.querySelectorAll(selector)) {
    if (input.type === 'checkbox') {
      input.checked = Boolean(contextValue(scope, path));
    } else {
      input.value = inputValueFor(scope, path);
    }
  }
}

function applyInputEdit(input) {
  const scope = input.dataset.scope;
  const path = input.dataset.path;
  if (!scope || !path) return;

  if (input.type === 'checkbox') {
    if (input.checked) setPath(state.context[scope], path, true);
    else deletePath(state.context[scope], path);
  } else if (input.value.trim() === '') {
    deletePath(state.context[scope], path);
  } else if (input.dataset.kind === 'text') {
    setPath(state.context[scope], path, input.value);
  } else {
    const value = Number(input.value);
    if (!Number.isFinite(value)) return;
    setPath(state.context[scope], path, value);
  }
  syncFieldInputs(scope, path);
  scheduleRender();
}

/* ------------------------------------------------------------------ *
 * Talent index and search
 * ------------------------------------------------------------------ */

function isHiddenCategory(name) {
  return HIDDEN_CATEGORY_NAMES.has(String(name || '').trim().toLowerCase());
}

function buildCategoryIndex(talents, categoryNames) {
  state.categoryMap = new Map();
  state.index = (Array.isArray(talents) ? talents : []).filter((talent) => {
    const type = Array.isArray(talent.type) ? talent.type : [];
    return !isHiddenCategory(talent.category || type[0]);
  });

  for (const talent of state.index) {
    const type = Array.isArray(talent.type) ? talent.type : [];
    const name = talent.category || type[0] || 'Uncategorised';
    let category = state.categoryMap.get(name);
    if (!category) {
      category = { name, type: type[0] || name, talents: [] };
      state.categoryMap.set(name, category);
    }
    if (!category.type && type[0]) category.type = type[0];
    category.talents.push(talent);
  }

  for (const name of categoryNames) {
    if (!name || isHiddenCategory(name) || state.categoryMap.has(name)) continue;
    state.categoryMap.set(name, { name, type: name, talents: [] });
  }

  for (const category of state.categoryMap.values()) {
    category.talents.sort(compareTalents);
  }

  state.categories = Array.from(state.categoryMap.values())
    .sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }));

  state.indexReady = true;
  elements.searchHint.textContent = state.index.length.toLocaleString()
    + ' talents in ' + state.categories.length.toLocaleString() + ' categories';
}

function compareTalents(a, b) {
  const aTier = Number(Array.isArray(a.type) ? a.type[1] : 0) || 0;
  const bTier = Number(Array.isArray(b.type) ? b.type[1] : 0) || 0;
  if (aTier !== bTier) return aTier - bTier;
  return String(a.name || '').localeCompare(String(b.name || ''), undefined, { sensitivity: 'base' });
}

function findCategory(name) {
  if (!name) return null;
  const direct = state.categoryMap.get(name);
  if (direct) return direct;
  const lower = String(name).toLowerCase();
  for (const category of state.categories) {
    if (category.name.toLowerCase() === lower || category.type.toLowerCase() === lower) return category;
  }
  return null;
}

async function loadIndex() {
  try {
    const requests = [apiFetch('/talents'), apiFetch('/categories').catch(() => ({ categories: [] }))];
    const [talentData, categoryData] = await Promise.all(requests);
    const names = Array.isArray(categoryData.categories) ? categoryData.categories : [];
    buildCategoryIndex(talentData.talents || [], names);
    if (elements.search.value) renderSearchResults(elements.search.value);
    if (state.vault && !state.view) autoOpenVaultCategory();
  } catch (error) {
    elements.searchHint.className = 'search-hint is-error';
    elements.searchHint.textContent = 'Could not load talent index: ' + (error.message || 'unknown error');
  }
}

function searchMatches(query) {
  const q = query.trim().toLowerCase();
  if (!q) {
    return {
      categories: state.categories.slice(0, MAX_SEARCH_CATEGORIES),
      talents: [],
    };
  }

  const categories = [];
  for (const category of state.categories) {
    const name = category.name.toLowerCase();
    const type = String(category.type || '').toLowerCase();
    let rank = -1;
    if (name.startsWith(q)) rank = 0;
    else if (type.startsWith(q)) rank = 1;
    else if (name.includes(q)) rank = 2;
    else if (type.includes(q)) rank = 3;
    if (rank >= 0) categories.push({ category, rank });
  }
  categories.sort((a, b) => a.rank - b.rank || a.category.name.localeCompare(b.category.name));
  const categoryResults = categories.slice(0, MAX_SEARCH_CATEGORIES).map((item) => item.category);

  const talents = [];
  for (const talent of state.index) {
    const name = String(talent.name || '').toLowerCase();
    const id = String(talent.id || '').toLowerCase();
    const category = String(talent.category || '').toLowerCase();
    const type = Array.isArray(talent.type) ? String(talent.type[0] || '').toLowerCase() : '';
    let rank = -1;
    if (name.startsWith(q)) rank = 0;
    else if (id.startsWith(q)) rank = 1;
    else if (name.includes(q)) rank = 2;
    else if (id.includes(q)) rank = 3;
    else if (category.includes(q) || type.includes(q)) rank = 4;
    if (rank >= 0) talents.push({ talent, rank });
  }
  talents.sort((a, b) => a.rank - b.rank
    || String(a.talent.name || '').localeCompare(String(b.talent.name || '')));
  const talentResults = talents.slice(0, MAX_SEARCH_TALENTS).map((item) => item.talent);

  return { categories: categoryResults, talents: talentResults };
}

function categoryForTalent(talent) {
  const type = Array.isArray(talent.type) ? talent.type : [];
  return findCategory(talent.category) || findCategory(type[0]);
}

function renderSearchResults(query) {
  if (!state.indexReady) return;
  const matches = searchMatches(query);

  state.searchItems = [];
  for (const category of matches.categories) {
    state.searchItems.push({ kind: 'category', category });
  }
  for (const talent of matches.talents) {
    state.searchItems.push({ kind: 'talent', talent, category: categoryForTalent(talent) });
  }
  state.searchActive = -1;

  elements.searchResults.replaceChildren();
  if (!state.searchItems.length) {
    elements.searchResults.append(el('div', 'search-empty', 'No matching talents or categories.'));
    elements.searchResults.hidden = false;
    elements.search.setAttribute('aria-expanded', 'true');
    return;
  }

  if (matches.categories.length) {
    elements.searchResults.append(el('div', 'search-group-label', 'Categories'));
    for (const category of matches.categories) {
      elements.searchResults.append(searchOption('category', category.name, 'Category',
        category.talents.length + ' talents', query, category));
    }
  }
  if (matches.talents.length) {
    elements.searchResults.append(el('div', 'search-group-label', 'Talents'));
    for (const talent of matches.talents) {
      const category = categoryForTalent(talent);
      const tier = Array.isArray(talent.type) ? talent.type[1] : '';
      elements.searchResults.append(searchOption('talent', talent.name, tier ? 'Tier ' + tier : 'Talent',
        category?.name || talent.id, query, talent, category));
    }
  }

  elements.searchResults.hidden = false;
  elements.search.setAttribute('aria-expanded', 'true');
}

function searchOption(kind, name, kindLabel, meta, query, payload, category) {
  const button = el('button', 'search-option');
  button.type = 'button';
  button.setAttribute('role', 'option');
  button.dataset.kind = kind;
  button.innerHTML = '<span class="option-mark">' + (kind === 'category' ? 'C' : 'T') + '</span>'
    + '<span class="option-name">' + highlightText(name || '', query) + '</span>'
    + '<span class="option-kind">' + escapeHtml(kindLabel) + '</span>';
  const metaNode = el('span', 'option-meta', meta || '');
  metaNode.style.gridColumn = '2 / 4';
  // The meta line sits under the name without making the row taller.
  button.style.gridTemplateColumns = 'auto minmax(0, 1fr) auto';
  button.style.rowGap = '1px';
  button.append(metaNode);
  button.addEventListener('click', () => {
    hideSearchResults();
    if (kind === 'category') {
      elements.search.value = payload.name;
      openCategory(payload.name);
    } else {
      elements.search.value = payload.name;
      if (category) openCategory(category.name, payload.id);
    }
  });
  return button;
}

function hideSearchResults() {
  elements.searchResults.hidden = true;
  elements.search.setAttribute('aria-expanded', 'false');
  state.searchActive = -1;
  for (const option of elements.searchResults.querySelectorAll('.search-option.is-active')) {
    option.classList.remove('is-active');
  }
}

function moveSearchActive(delta) {
  const options = Array.from(elements.searchResults.querySelectorAll('.search-option'));
  if (!options.length) return;
  state.searchActive = (state.searchActive + delta + options.length) % options.length;
  options.forEach((option, index) => {
    const active = index === state.searchActive;
    option.classList.toggle('is-active', active);
    option.setAttribute('aria-selected', active ? 'true' : 'false');
    if (active) option.scrollIntoView({ block: 'nearest' });
  });
}

function chooseActiveSearch() {
  const options = Array.from(elements.searchResults.querySelectorAll('.search-option'));
  if (!options.length) return;
  if (state.searchActive < 0) {
    options[0].click();
    return;
  }
  options[state.searchActive].click();
}

/* ------------------------------------------------------------------ *
 * Category view
 * ------------------------------------------------------------------ */

function selectedVaultTalent(talent) {
  if (!state.vault) return null;
  if (talent.id && state.vaultTalentsById.has(String(talent.id).toUpperCase())) {
    return state.vaultTalentsById.get(String(talent.id).toUpperCase());
  }
  const byCategory = (state.vaultTalentsByCategory.get((talent.category || '').toLowerCase()) || [])
    .find((item) => String(item.name || '').toLowerCase() === String(talent.name || '').toLowerCase());
  if (byCategory) return byCategory;
  return state.vaultTalentsByName.get(String(talent.name || '').toLowerCase()) || null;
}

function validNumber(value) {
  return value !== null && value !== undefined && value !== ''
    && Number.isFinite(Number(value));
}

function categoryMastery(category) {
  if (state.vault) {
    const vaultCategory = state.vaultCategories.get(category.name.toLowerCase());
    if (vaultCategory && validNumber(vaultCategory.mastery) && Number(vaultCategory.mastery) > 0) {
      return Number(vaultCategory.mastery);
    }
    for (const talent of category.talents) {
      const vaultTalent = selectedVaultTalent(talent);
      if (vaultTalent && validNumber(vaultTalent.mastery) && Number(vaultTalent.mastery) > 0) {
        return Number(vaultTalent.mastery);
      }
    }
  }
  return DEFAULT_MASTERY;
}

function adeptBonus(mastery) {
  return state.adept ? 1.5 * mastery : 0;
}

function setAdept(enabled) {
  const wasAdept = state.adept;
  state.adept = Boolean(enabled);
  storageSet(ADEPT_SETTING, state.adept ? 'true' : 'false');

  if (state.view) {
    const bonus = 1.5 * state.view.mastery;
    const delta = (state.adept ? bonus : 0) - (wasAdept ? bonus : 0);
    for (const [id, level] of state.view.levels) {
      level.effective = Math.max(0, Math.min(1000, level.effective + delta));
      const effectiveInput = elements.results.querySelector(
        '[data-level-id="' + CSS.escape(id) + '"][data-level-kind="effective"]',
      );
      if (effectiveInput) effectiveInput.value = formatNumber(level.effective);
    }
  }
  scheduleRender();
}

function createLevelState(category) {
  const mastery = categoryMastery(category);
  const levels = new Map();
  for (const talent of category.talents) {
    const vaultTalent = selectedVaultTalent(talent);
    const talentMax = validNumber(talent.points) ? Number(talent.points) : DEFAULT_POINTS;
    let raw = vaultTalent && validNumber(vaultTalent.raw_level)
      ? Number(vaultTalent.raw_level)
      : (state.vault ? 0 : talentMax);
    raw = Math.max(0, Math.min(1000, raw));
    let effective = vaultTalent && validNumber(vaultTalent.effective_level)
      ? Number(vaultTalent.effective_level)
      : raw * mastery;
    effective += adeptBonus(mastery);
    effective = Math.max(0, Math.min(1000, effective));
    levels.set(talent.id, { raw, effective });
  }
  return { mastery, levels };
}

function openCategory(name, selectedTalentId = null, options = {}) {
  const category = findCategory(name);
  if (!category) {
    setStatus('Could not find talent category: ' + name, 'error');
    return;
  }

  const previousScroll = options.keepAtTop ? window.scrollY : null;
  const { mastery, levels } = createLevelState(category);
  state.view = {
    category,
    categoryName: category.name,
    selectedTalentId,
    mastery,
    levels,
    results: new Map(),
    loading: false,
    serial: 0,
    scrollToSelected: Boolean(selectedTalentId && !options.keepAtTop),
  };

  renderCategoryFrame();
  requestTalentRender();

  if (previousScroll !== null) window.scrollTo({ top: previousScroll });
  if (!options.keepAtTop && !selectedTalentId) {
    elements.results.scrollIntoView({ block: 'start', behavior: 'smooth' });
  }
  if (selectedTalentId && !options.keepAtTop) {
    const card = elements.results.querySelector('[data-talent-id="' + CSS.escape(selectedTalentId) + '"]');
    if (card) card.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }
}

function renderViewHeaderIdentity() {
  if (!state.view) return;
  // Re-opening the same category re-applies vault mastery/levels after a
  // character change, without losing the current search text.
  if (state.vault) {
    const category = findCategory(state.view.categoryName);
    if (category) openCategory(category.name, state.view.selectedTalentId, { keepAtTop: true });
  }
}

function categoryType(category) {
  const first = category.talents[0];
  const type = first && Array.isArray(first.type) ? first.type[0] : category.type;
  return type || category.name;
}

function renderCategoryFrame() {
  const view = state.view;
  if (!view) return;
  const category = view.category;

  const wrapper = el('div', 'category-view');
  const header = el('header', 'category-header');

  const titleRow = el('div', 'category-title-row');
  titleRow.append(el('h2', '', category.name));
  titleRow.append(el('span', 'category-type', categoryType(category)));
  header.append(titleRow);

  const tierCounts = new Map();
  for (const talent of category.talents) {
    const tier = Array.isArray(talent.type) ? talent.type[1] : null;
    if (tier) tierCounts.set(tier, (tierCounts.get(tier) || 0) + 1);
  }
  const tierText = Array.from(tierCounts.keys()).length
    ? Array.from(tierCounts.keys()).sort((a, b) => Number(a) - Number(b)).join(', ')
    : '';
  const subtitleRow = el('div', 'category-subtitle-row');
  subtitleRow.append(el('div', 'category-subtitle',
    category.talents.length + ' talents' + (tierText ? ' · tiers ' + tierText : '')));
  subtitleRow.append(el('div', 'render-note'));
  header.append(subtitleRow);

  const controls = el('div', 'category-controls');

  const masteryField = el('label', 'inline-field is-mastery');
  masteryField.append(el('span', '', 'Mastery'));
  const masteryInput = document.createElement('input');
  masteryInput.type = 'number';
  masteryInput.step = '0.1';
  masteryInput.min = '0.1';
  masteryInput.max = '10';
  masteryInput.value = formatNumber(view.mastery);
  masteryInput.id = 'category-mastery';
  masteryField.append(masteryInput);
  controls.append(masteryField);

  const adeptField = el('label', 'inline-field is-toggle');
  adeptField.title = 'Adept prodigy: +1.5 talent levels';
  const adeptInput = document.createElement('input');
  adeptInput.type = 'checkbox';
  adeptInput.id = 'adept-toggle';
  adeptInput.checked = state.adept;
  adeptField.append(adeptInput, el('span', '', 'Adept'));
  controls.append(adeptField);

  adeptInput.addEventListener('change', () => setAdept(adeptInput.checked));

  const pointsToggle = el('label', 'inline-field is-toggle');
  const pointsToggleInput = document.createElement('input');
  pointsToggleInput.type = 'checkbox';
  pointsToggleInput.id = 'show-points';
  pointsToggleInput.checked = state.showPoints;
  pointsToggle.append(pointsToggleInput, el('span', '', '1–5 points'));
  controls.append(pointsToggle);

  if (state.showPoints) {
    const legend = el('span', 'point-legend');
    legend.append(el('span', 'muted', 'Points:'));
    for (let point = 1; point <= 5; point += 1) {
      const chip = el('span', 'talent-point talent-point-' + point, String(point));
      chip.title = point === 1 ? '1 point' : point + ' points';
      legend.append(chip);
    }
    controls.append(legend);
  }

  const pointsField = el('label', 'inline-field');
  pointsField.append(el('span', '', 'All points'));
  const pointsInput = document.createElement('input');
  pointsInput.type = 'number';
  pointsInput.step = '1';
  pointsInput.min = '0';
  pointsInput.max = String(MAX_POINTS);
  pointsInput.value = String(DEFAULT_POINTS);
  pointsInput.id = 'category-points';
  pointsField.append(pointsInput);
  if (!state.showPoints) controls.append(pointsField);

  const applyButton = el('button', 'button small', 'Apply to all');
  applyButton.type = 'button';
  applyButton.id = 'apply-points';
  if (!state.showPoints) controls.append(applyButton);

  if (state.vault) {
    const resetButton = el('button', 'button small subtle', 'Reset to vault');
    resetButton.type = 'button';
    resetButton.id = 'reset-vault-levels';
    controls.append(resetButton);
  }

  const refreshButton = el('button', 'button small subtle', 'Refresh');
  refreshButton.type = 'button';
  refreshButton.id = 'refresh-render';
  controls.append(refreshButton);

  header.append(controls);
  wrapper.append(header);

  masteryInput.addEventListener('input', () => {
    const value = Number(masteryInput.value);
    if (!Number.isFinite(value) || value <= 0 || value > 10) return;
    view.mastery = value;
    for (const [id, level] of view.levels) {
      level.effective = Math.max(0, Math.min(1000, level.raw * view.mastery + adeptBonus(view.mastery)));
      const effectiveInput = elements.results.querySelector(
        '[data-level-id="' + CSS.escape(id) + '"][data-level-kind="effective"]',
      );
      if (effectiveInput) effectiveInput.value = formatNumber(level.effective);
    }
    scheduleRender();
  });

  masteryInput.addEventListener('change', () => {
    const value = Number(masteryInput.value);
    if (!Number.isFinite(value) || value <= 0 || value > 10) {
      masteryInput.value = formatNumber(view.mastery);
    }
  });

  applyButton.addEventListener('click', () => {
    const points = Math.max(0, Math.min(MAX_POINTS, Number(pointsInput.value) || 0));
    pointsInput.value = formatNumber(points);
    for (const [id, level] of view.levels) {
      level.raw = points;
      level.effective = Math.max(0, Math.min(1000, points * view.mastery + adeptBonus(view.mastery)));
      const rawInput = elements.results.querySelector(
        '[data-level-id="' + CSS.escape(id) + '"][data-level-kind="raw"]',
      );
      const effectiveInput = elements.results.querySelector(
        '[data-level-id="' + CSS.escape(id) + '"][data-level-kind="effective"]',
      );
      if (rawInput) rawInput.value = formatNumber(level.raw);
      if (effectiveInput) effectiveInput.value = formatNumber(level.effective);
    }
    scheduleRender();
  });

  pointsToggleInput.addEventListener('change', () => {
    state.showPoints = pointsToggleInput.checked;
    storageSet(SHOW_POINTS_SETTING, state.showPoints ? 'true' : 'false');
    renderCategoryFrame();
    requestTalentRender();
  });

  const resetButton = byId('reset-vault-levels');
  if (resetButton) {
    resetButton.addEventListener('click', () => {
      const reset = createLevelState(category);
      view.mastery = reset.mastery;
      view.levels = reset.levels;
      masteryInput.value = formatNumber(view.mastery);
      renderCategoryFrame();
      requestTalentRender();
    });
  }

  refreshButton.addEventListener('click', () => requestTalentRender());

  if (!category.talents.length) {
    wrapper.append(el('div', 'category-empty', 'This category has no indexed talents.'));
  } else {
    for (const talent of category.talents) {
      wrapper.append(buildTalentCard(talent));
    }
  }

  elements.results.replaceChildren(wrapper);
}

function imageUrl(image) {
  if (!image) return '';
  return 'https://te4.org/images/gfx-tome/talents/' + String(image).replace(/^\/+/, '');
}

function buildTalentCard(talent) {
  const view = state.view;
  const level = view.levels.get(talent.id) || { raw: 0, effective: 0 };
  const card = el('article', 'talent-card');
  card.dataset.talentId = talent.id;
  if (view.selectedTalentId === talent.id) card.classList.add('is-selected');

  const head = el('div', 'talent-head');

  const iconWrap = el('div', 'talent-icon talent-icon-fallback', String(talent.name || '?').slice(0, 1));
  if (talent.image) {
    const image = document.createElement('img');
    image.className = 'talent-icon';
    image.alt = '';
    image.loading = 'lazy';
    image.src = imageUrl(talent.image);
    image.addEventListener('error', () => image.replaceWith(iconWrap));
    iconWrap.replaceWith(image);
    head.append(image);
  } else {
    head.append(iconWrap);
  }

  const titleWrap = el('div', 'talent-title-wrap');
  const titleRow = el('div', 'talent-title-row');
  titleRow.append(el('h3', '', talent.name || talent.id));
  titleRow.append(el('span', 'talent-id', talent.id));
  titleWrap.append(titleRow);

  const tags = el('div', 'talent-tags');
  const mode = String(talent.mode || '');
  if (mode) tags.append(el('span', 'tag mode-' + mode, mode));
  const tier = Array.isArray(talent.type) ? talent.type[1] : null;
  if (tier) tags.append(el('span', 'tag', 'Tier ' + tier));
  if (talent.dlc) tags.append(el('span', 'tag', talent.dlc));
  titleWrap.append(tags);
  head.append(titleWrap);

  const levels = el('div', 'talent-levels');

  const rawField = el('label', 'inline-field');
  rawField.append(el('span', '', 'Points'));
  const rawInput = document.createElement('input');
  rawInput.type = 'number';
  rawInput.step = '1';
  rawInput.min = '0';
  rawInput.max = String(MAX_POINTS);
  rawInput.value = formatNumber(level.raw);
  rawInput.dataset.levelId = talent.id;
  rawInput.dataset.levelKind = 'raw';
  rawField.append(rawInput);
  levels.append(rawField);

  const effectiveField = el('label', 'inline-field');
  effectiveField.append(el('span', '', 'Effective'));
  const effectiveInput = document.createElement('input');
  effectiveInput.type = 'number';
  effectiveInput.step = '0.05';
  effectiveInput.min = '0';
  effectiveInput.max = '1000';
  effectiveInput.value = formatNumber(level.effective);
  effectiveInput.dataset.levelId = talent.id;
  effectiveInput.dataset.levelKind = 'effective';
  effectiveField.append(effectiveInput);
  levels.append(effectiveField);

  if (!state.showPoints) head.append(levels);
  card.append(head);

  const body = el('div', 'talent-body');
  body.append(el('div', 'talent-description muted', 'Rendering...'));
  card.append(body);

  rawInput.addEventListener('input', () => {
    const value = Number(rawInput.value);
    if (!Number.isFinite(value)) return;
    level.raw = Math.max(0, Math.min(1000, value));
    level.effective = Math.max(0, Math.min(1000, level.raw * view.mastery + adeptBonus(view.mastery)));
    effectiveInput.value = formatNumber(level.effective);
    scheduleRender();
  });

  effectiveInput.addEventListener('input', () => {
    const value = Number(effectiveInput.value);
    if (!Number.isFinite(value)) return;
    level.effective = Math.max(0, Math.min(1000, value));
    scheduleRender();
  });

  card.addEventListener('click', (event) => {
    if (event.target.closest('input, button, a')) return;
    view.selectedTalentId = talent.id;
    for (const other of elements.results.querySelectorAll('.talent-card')) {
      other.classList.toggle('is-selected', other.dataset.talentId === talent.id);
    }
  });

  return card;
}

const scheduleRender = debounce(() => requestTalentRender(), 260);

async function requestTalentRender() {
  const view = state.view;
  if (!view) return;

  if (!view.category.talents.length) {
    view.loading = false;
    setRenderNote('');
    return;
  }

  const serial = ++state.requestSerial;
  view.serial = serial;
  view.loading = true;
  setRenderNote('Rendering...');

  const payload = {
    player: state.context.player,
    derived: state.context.derived,
    show_points: state.showPoints,
    adept: state.adept,
    talents: view.category.talents.map((talent) => {
      const level = view.levels.get(talent.id) || { raw: 0, effective: 0 };
      return {
        id: talent.id,
        mastery: view.mastery,
        raw_level: level.raw,
        effective_level: level.effective,
      };
    }),
  };

  try {
    const data = await apiFetch('/talents', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (serial !== state.requestSerial || !state.view || state.view.categoryName !== view.categoryName) return;

    view.results = new Map();
    for (const result of data.results || []) {
      view.results.set(String(result.id || '').toUpperCase(), result);
    }
    for (const talent of view.category.talents) {
      const result = view.results.get(String(talent.id).toUpperCase());
      renderTalentBody(talent, result);
    }
    view.loading = false;
    setRenderNote('');
    if (view.scrollToSelected && view.selectedTalentId) {
      view.scrollToSelected = false;
      const card = elements.results.querySelector(
        '[data-talent-id="' + CSS.escape(view.selectedTalentId) + '"]',
      );
      if (card) card.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }
  } catch (error) {
    if (serial !== state.requestSerial) return;
    view.loading = false;
    setRenderNote('Render failed', true);
    for (const talent of view.category.talents) {
      const body = cardBody(talent.id);
      if (body) body.replaceChildren(el('div', 'talent-error', error.message || 'Could not render talent.'));
    }
  }
}

function setRenderNote(text, error = false) {
  let note = elements.results.querySelector('.category-header .render-note');
  if (!note) {
    const row = elements.results.querySelector('.category-header .category-subtitle-row');
    if (!row) return;
    note = el('div', 'render-note');
    row.append(note);
  }
  note.textContent = text || '';
  note.style.color = error ? 'var(--red)' : '';
}

function cardBody(talentId) {
  const card = elements.results.querySelector('[data-talent-id="' + CSS.escape(talentId) + '"]');
  return card ? card.querySelector('.talent-body') : null;
}

function renderTalentBody(talent, result) {
  const body = cardBody(talent.id);
  if (!body) return;

  if (!result) {
    body.replaceChildren(el('div', 'talent-error', 'No render result for this talent.'));
    return;
  }
  if (!result.ok) {
    body.replaceChildren(el('div', 'talent-error', result.error || 'Render failed.'));
    return;
  }

  const data = result.talent || {};
  const description = el('div', 'talent-description');
  description.innerHTML = sanitizeHtml(data.description || 'No description available.');
  body.replaceChildren(description);

  const meta = el('div', 'talent-meta');
  const addMeta = (label, value) => {
    if (value === undefined || value === null || value === '') return;
    const chip = el('span', 'meta-chip');
    const text = String(value);
    const target = el('span', 'meta-value');
    if (text.includes('<')) target.innerHTML = sanitizeHtml(text);
    else target.textContent = text;
    chip.append(el('strong', '', label + ': '), target);
    meta.append(chip);
  };
  addMeta('Range', data.range);
  addMeta('Cooldown', data.cooldown);
  addMeta('Cost', data.cost);
  addMeta('Use speed', data.use_speed);
  addMeta('Points', data.points);
  addMeta('Mastery', data.mastery !== undefined ? formatNumber(Number(data.mastery)) : '');
  if (meta.childElementCount) body.append(meta);

  const requirement = requirementForLevel(data, state.view?.levels.get(talent.id)?.raw || 0);
  if (requirement) {
    const req = el('div', 'requirements');
    req.append(el('strong', '', 'Requires'));
    req.append(el('div', '', requirement));
    body.append(req);
  }

  const warnings = Array.isArray(data.warnings) ? data.warnings : [];
  if (warnings.length) {
    body.append(el('div', 'talent-warnings', warnings.join(' · ')));
  }
}

function requirementForLevel(talent, rawLevel) {
  if (!Array.isArray(talent.require) || !talent.require.length) return '';
  const index = Math.min(talent.require.length - 1, Math.max(0, Math.ceil(rawLevel) - 1));
  return String(talent.require[index] || '').trim();
}

function sanitizeHtml(html) {
  const documentFragment = new DOMParser().parseFromString(String(html), 'text/html');
  const blocked = 'script,style,iframe,object,embed,link,meta,form,input,textarea,select,button';
  for (const node of documentFragment.querySelectorAll(blocked)) node.remove();
  for (const node of documentFragment.body.querySelectorAll('*')) {
    for (const attribute of Array.from(node.attributes)) {
      const name = attribute.name.toLowerCase();
      const value = attribute.value || '';
      if (name.startsWith('on') || name === 'src' || name === 'href' || name === 'xlink:href') {
        node.removeAttribute(attribute.name);
      } else if (name === 'style' && /url\s*\(|expression\s*\(|javascript:/i.test(value)) {
        node.removeAttribute(attribute.name);
      }
    }
  }
  return documentFragment.body.innerHTML;
}

/* ------------------------------------------------------------------ *
 * Events
 * ------------------------------------------------------------------ */

for (const tab of elements.tabs) {
  tab.addEventListener('click', () => switchPane(tab.dataset.pane));
}

elements.vaultLoad.addEventListener('click', () => {
  state.vaultListing = null;
  loadVault(elements.vaultUrl.value);
});

elements.vaultUrl.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    state.vaultListing = null;
    loadVault(elements.vaultUrl.value);
  }
});

elements.userLoad.addEventListener('click', loadUserCharacters);
elements.username.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    loadUserCharacters();
  }
});

elements.charactersBase.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    elements.saveSettings.click();
  }
});

elements.saveSettings.addEventListener('click', () => {
  const raw = elements.charactersBase.value.trim();
  const value = raw ? normaliseBase(raw) : '';
  if (value) {
    try {
      new URL(value);
    } catch {
      setStatus('Character service URL is not valid.', 'error');
      return;
    }
  }
  state.charactersBase = value;
  elements.charactersBase.value = state.charactersBase;
  storageSet(CHARACTERS_SETTING, state.charactersBase);
  setStatus(
    state.charactersBase
      ? 'Character service URL saved.'
      : 'Using this server for character lookups.',
    'ok',
  );
});

elements.advancedFields.addEventListener('input', (event) => {
  const input = event.target.closest('input');
  if (input) applyInputEdit(input);
});

elements.advancedFields.addEventListener('change', (event) => {
  const input = event.target.closest('input[type="checkbox"]');
  if (input) applyInputEdit(input);
});

for (const input of [elements.powerPhysical, elements.powerSpell, elements.powerMind]) {
  input.addEventListener('input', () => applyInputEdit(input));
}

elements.clearContext.addEventListener('click', () => {
  state.context = { player: {}, derived: {} };
  renderAdvancedFields();
  syncPowerInputs();
  scheduleRender();
});

elements.clearCharacter.addEventListener('click', clearCharacter);

elements.search.addEventListener('input', () => {
  renderSearchResults(elements.search.value);
});

elements.search.addEventListener('focus', () => {
  renderSearchResults(elements.search.value);
});

elements.search.addEventListener('keydown', (event) => {
  if (event.key === 'ArrowDown') {
    event.preventDefault();
    if (elements.searchResults.hidden) renderSearchResults(elements.search.value);
    moveSearchActive(1);
  } else if (event.key === 'ArrowUp') {
    event.preventDefault();
    moveSearchActive(-1);
  } else if (event.key === 'Enter') {
    event.preventDefault();
    chooseActiveSearch();
  } else if (event.key === 'Escape') {
    hideSearchResults();
    elements.search.blur();
  }
});

document.addEventListener('click', (event) => {
  if (!elements.searchWrap.contains(event.target)) hideSearchResults();
});

document.addEventListener('keydown', (event) => {
  const target = event.target;
  const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT');
  if (event.key === '/' && !typing && !event.metaKey && !event.ctrlKey && !event.altKey) {
    event.preventDefault();
    elements.search.focus();
  }
});

/* ------------------------------------------------------------------ *
 * Boot
 * ------------------------------------------------------------------ */

renderAdvancedFields();
syncPowerInputs();
loadHealth();
setInterval(loadHealth, 60000);
loadIndex();
