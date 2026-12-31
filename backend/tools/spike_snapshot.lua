-- T0.3 snapshot replay spike.
--
-- Run from backend/.runtime after the runtime tree has been prepared (starting
-- the server does this, or call server.prepare_runtime):
--
--   TOME_VERSION=1.7.6 \
--   TOME_BACKEND=/path/to/backend/lua \
--   luajit /path/to/backend/tools/spike_snapshot.lua
--
-- The fixture path defaults to backend/fixtures/snapshot-late.json. Override it
-- with TOME_SNAPSHOT_OUT. The output is canonical JSON with sorted object keys,
-- so two runs are byte-identical.

local backend = assert(os.getenv('TOME_BACKEND'), 'TOME_BACKEND is not set')
package.path = backend .. '/?.lua;' .. backend .. '/lib/?.lua;' .. package.path

-- Engine bootstrap prints a lot of loading chatter. Keep stdout quiet; the
-- fixture is the only output that matters here.
local function stderr(...)
    local parts = {}
    for i = 1, select('#', ...) do parts[#parts + 1] = tostring(select(i, ...)) end
    io.stderr:write(table.concat(parts, '\t') .. '\n')
end
print = stderr

local json = require 'lib.json4lua.json.json'
require 'tip.engine'

local state = require 'builder_state'
local Actor = require 'mod.class.Actor'

local version = assert(os.getenv('TOME_VERSION'), 'TOME_VERSION is not set')
local out_path = os.getenv('TOME_SNAPSHOT_OUT')
if not out_path or out_path == '' then
    if version ~= '1.7.6' then
        error('spike_snapshot: set TOME_SNAPSHOT_OUT for ToME ' .. version
            .. ' local testing; checked-in fixture targets 1.7.6')
    end
    out_path = backend .. '/../fixtures/snapshot-late.json'
end

-- A late-game Cornac Adventurer. `base` is the birth-seeded state (Cornac
-- stats are 10 + 2, Adventurer starts with Shoot and Combat Training), and the
-- ops replay the build: open the fire-drake tree, raise its mastery, spend
-- five points in Wing Buffet (an on_learn talent), then enable Adept through
-- the toggle so the still-unknown-in-base T_ADEPT is learned after the ops.
local character = {
    schema = 1,
    id = '00000000-0000-4000-8000-000000000003',
    name = 'Spike the level 50 Cornac Adventurer',
    origin = 'new',
    identity = {
        race = 'Human',
        subrace = 'Cornac',
        class = 'Adventurer',
        subclass = 'Adventurer',
        sex = 'Female',
    },
    campaign = {
        world = "Maj'Eyal",
        difficulty = 'Insane',
        permadeath = 'Roguelike',
    },
    level = 50,
    base = {
        stats = {
            str = 12, dex = 12, mag = 12, wil = 12, cun = 12, con = 12,
        },
        inc_stats = {},
        talents = {
            T_SHOOT = 1,
        },
        talents_types = {
            ['technique/combat-training'] = { known = true, mastery = 1.0 },
        },
        permanent_items = {},
    },
    ops = {
        { op = 'learn_category', id = 'wild-gift/fire-drake' },
        { op = 'set_mastery', id = 'wild-gift/fire-drake', mastery = 1.3 },
        { op = 'learn_talent', id = 'T_WING_BUFFET', level = 5 },
    },
    overrides = {
        derived = {},
        effective_levels = {},
        mastery = {},
        player = {},
    },
    pools = {
        mode = 'computed',
        manual = {},
    },
    toggles = {
        adept = true,
        adept_passive_fix = true,
        antimagic = false,
        antimagic_adept = false,
        christmas = false,
        writhing_ring = false,
        heart = 'none',
        elixir_focus = false,
        elixir_foundations = false,
        elixir_brawn = false,
        elixir_stoneskin = false,
    },
    meta = {
        createdAt = '2026-11-29T00:00:00Z',
        updatedAt = '2026-11-29T00:00:00Z',
        engineVersion = '1.7.6',
        dlcs = {},
    },
}

local baseline_player = game.player
local snapshot = state.handle({ character = character })
assert(type(snapshot) == 'table', 'builder_state returned no table')
assert(snapshot.ok == nil, ('snapshot failed: %s'):format(tostring(snapshot.error)))
assert(game.player == baseline_player, 'snapshot did not restore game.player')

-- T_WING_BUFFET's on_learn raises fire resistance and attack; this is the
-- isolation/replay smoke check for the fixture.
local fire = snapshot.context and snapshot.context.player
    and snapshot.context.player.resists
    and snapshot.context.player.resists.FIRE
assert(fire and fire >= 5, 'on_learn talent was not applied to the fake player')
assert((snapshot.known.talents.T_WING_BUFFET or 0) == 5, 'Wing Buffet raw level mismatch')
assert((snapshot.effectiveLevels.T_WING_BUFFET or 0) > 5, 'Adept did not raise the effective level')
assert(snapshot.prodigies and #snapshot.prodigies.known > 0, 'Adept was not recorded as a prodigy')

-- Derived state must come from the engine, not call_number()'s zero fallback.
-- The fake actor has numeric stat ids and max_stat set, so these accessors
-- exercise getMag()/getWil()/getCon() instead of throwing.
local derived = snapshot.context.derived
for _, key in ipairs({ 'spellpower', 'mindpower', 'physicalpower' }) do
    assert(type(derived[key]) == 'number' and derived[key] > 0,
        ('derived.%s is zero or missing'):format(key))
end
for _, key in ipairs({
    'physical_save', 'spell_save', 'mental_save',
    'physical_crit', 'spell_crit', 'mind_crit', 'defense',
}) do
    assert(type(derived[key]) == 'number' and derived[key] > 0,
        ('derived.%s is zero or missing'):format(key))
end
assert(type(derived.armor) == 'number', 'derived.armor missing')
assert(derived.resists and math.abs(derived.resists.FIRE - 5) < 1e-9,
    'on_learn fire resistance was not reflected in derived.resists')

-- Touch the same global talent registry the worker's renderer uses. If the
-- fake actor leaked into it, the normal T_FLAME render path would see it too.
assert(Actor.talents_def.T_FLAME, 'T_FLAME missing from the engine talent registry')

local encoded = json.encode(snapshot, { sort_keys = true, indent = 2 }) .. '\n'
local handle = assert(io.open(out_path, 'wb'), 'cannot open ' .. out_path)
handle:write(encoded)
handle:close()

stderr(('wrote %s (%d bytes)'):format(out_path, #encoded))
