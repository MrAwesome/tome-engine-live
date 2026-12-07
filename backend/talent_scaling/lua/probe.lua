-- Long-lived Lua probe for the talent scaling extractor.
--
-- Loads the ToME engine once, prints READY, then speaks JSON lines over
-- stdin/stdout.  All engine chatter is redirected to stderr so stdout stays a
-- protocol-only channel.

-- The file is also loadable as a module by the standalone spec.  When
-- required, TOME_BACKEND is intentionally absent; return the pure helpers
-- without touching the engine.  Direct execution still requires the backend.
local module_name = ...

-- Keep the unpatched iterator so a request-scoped swap can always be undone.
local original_pairs = pairs

-- Keys have no natural order across types, so rank them by type and then by
-- value.  Tables, functions, and userdata have no stable order; tostring()
-- keeps the comparator consistent within a single process.
local key_type_rank = { number = 1, string = 2, boolean = 3 }
local function compare_keys(a, b)
    local ta, tb = type(a), type(b)
    if ta ~= tb then
        local ra, rb = key_type_rank[ta] or 4, key_type_rank[tb] or 4
        if ra ~= rb then return ra < rb end
        return ta < tb
    end
    if ta == 'number' or ta == 'string' then return a < b end
    if ta == 'boolean' then return (not a) and b end
    return tostring(a) < tostring(b)
end

-- Replacement for pairs() that iterates keys in a deterministic order.
--
-- LuaJIT randomizes its string hash seed per process, so plain pairs() can
-- return keys in a different order on every run.  Use this when generating
-- output that should have stable ordering and diffs.
local function sorted_pairs(t)
    local keys = {}
    for k in next, t do keys[#keys + 1] = k end
    table.sort(keys, compare_keys)
    local i = 0
    return function()
        i = i + 1
        local k = keys[i]
        if k ~= nil then return k, t[k] end
    end
end

-- Run fn with the global pairs() replaced by sorted_pairs().  The original is
-- restored on both success and error so a failing render cannot leak the patch
-- into later requests.  ``enabled`` is false for the default, unsorted mode.
local function with_sorted_pairs(enabled, fn)
    if not enabled then return fn() end
    local saved = _G.pairs
    _G.pairs = sorted_pairs
    local results = { pcall(fn) }
    _G.pairs = saved
    if not results[1] then error(results[2], 0) end
    return unpack(results, 2)
end

local M = {
    sorted_pairs = sorted_pairs,
    with_sorted_pairs = with_sorted_pairs,
}

if module_name then
    return M
end

local function stderr(...)
    local parts = {}
    for i = 1, select('#', ...) do parts[#parts + 1] = tostring(select(i, ...)) end
    io.stderr:write(table.concat(parts, '\t') .. '\n')
end
print = stderr

local backend = assert(os.getenv('TOME_BACKEND'), 'TOME_BACKEND is not set')
package.path = backend .. '/?.lua;' .. backend .. '/lib/?.lua;' .. package.path

local scaling_lua = assert(os.getenv('TOME_SCALING_LUA'), 'TOME_SCALING_LUA is not set')
package.path = scaling_lua .. '/?.lua;' .. package.path

local json = require 'lib.json4lua.json.json'
local trace = require 'trace'

print = stderr

local PROTOCOL_VERSION = trace.PROTOCOL_VERSION

-- Visibility policy from docs/render-scope.md.  The renderer keeps the same
-- list in backend/lua/tome_descriptions.lua; this project cannot import that
-- service file, so the four ids are duplicated here deliberately.
local BLACKLIST_TALENT = {
    ['T_SHERTUL_FORTRESS_GETOUT'] = true,
    ['T_SHERTUL_FORTRESS_BEAM'] = true,
    ['T_SHERTUL_FORTRESS_ORBIT'] = true,
    ['T_GLOBAL_CD'] = true,
}

local function starts(value, prefix)
    return type(value) == 'string' and value:sub(1, #prefix) == prefix
end

-- Return (visible, reason).  Reason is nil for visible talents.  The
-- mindslayer clause must run before the generic hide clause because it is the
-- more specific explanation for those talents.
local function talent_visibility(t, category, blacklist)
    local id = t.id
    local type_name = t.type and t.type[1] or nil
    if t.hide == 'always' then return false, 'hidden_always' end
    if category and category.hide == true then return false, 'category_hidden' end
    if id and blacklist and blacklist[id] then return false, 'blacklist' end
    if t.is_inscription and id and id:match('.+_[2-9]') then
        return false, 'inscription_variant'
    end
    if t.hide == true and starts(type_name, 'psionic/') and t.autolearn_mindslayer then
        return false, 'mindslayer_variant'
    end
    if t.hide == true then return false, 'hidden' end
    return true, nil
end

-- The engine stamps each talent category with its source tag while loading
-- module data: game/modules/tome/data/talents.lua:43-53 sets
-- t.source = <addon short name> for /data-<short name>/ files and
-- '@vanilla@' for /data/talents/ files.  Return both the legacy kind and the
-- engine-provided addon id so the Python side never infers origin from ids.
--
-- Do not rely on tip.dlc / t._dlc for this: backend/lua/tip/utils.lua:159-169
-- only matches source[2] == 'dlc', but addon data mounts at /data-<short>/, so
-- it yields nil for every addon talent.  A base talent whose info an addon
-- patches (T_STONE_FORTRESS via cults) still keeps the vanilla category tag and
-- is reported as base; that is deliberate, the talent itself is base content.
local function talent_source(t, category)
    local tag = category and category.source or nil
    if not tag or tag == '@vanilla@' then return 'base', nil end
    return 'addon', tag
end

-- Enumerate every talents_def id exactly once in sorted order.  The caller is
-- responsible for applying limits, but never for re-deriving visibility.
local function enumerate_candidates(talents_def, types_def, blacklist)
    local ids = {}
    for id in pairs(talents_def or {}) do ids[#ids + 1] = id end
    table.sort(ids)
    local out = {}
    for _, id in ipairs(ids) do
        local t = talents_def[id] or {}
        local type_name = t.type and t.type[1] or nil
        local category = type_name and (types_def or {})[type_name] or nil
        local visible, reason = talent_visibility(t, category, blacklist)
        local source_kind, addon_id = talent_source(t, category)
        out[#out + 1] = {
            id = id,
            name = t.name,
            hide = t.hide,
            type = type_name,
            source = source_kind,
            -- Engine provenance from the category tag (talents.lua:43-53).
            addon_id = addon_id,
            -- Secondary hint only: tip.engine's hookNew sets t._dlc while the
            -- addon's data file is on the stack (backend/lua/tip/engine.lua:255).
            dlc = t._dlc,
            visible = visible,
            reason = reason,
        }
    end
    return out
end

-- Test hook: the Python unit tests exercise the pure visibility/enumeration
-- helpers without loading the engine.  The mode is opt-in and reads JSON lines
-- from stdin, then exits before require 'tip.engine'.
if os.getenv('TOME_PROBE_ENUMERATE_FIXTURES') == '1' then
    for line in io.stdin:lines() do
        if line:match('%S') then
            local ok, fixture = pcall(json.decode, line)
            if not ok or type(fixture) ~= 'table' then
                io.stdout:write(json.encode({ ok = false, error = 'bad fixture' }, { sort_keys = true }), '\n')
            elseif fixture.talents_def then
                local talents = enumerate_candidates(
                    fixture.talents_def,
                    fixture.talents_types_def or {},
                    fixture.blacklist_talent or {}
                )
                io.stdout:write(json.encode({
                    ok = true,
                    protocol_version = PROTOCOL_VERSION,
                    total = #talents,
                    talents = talents,
                }, { sort_keys = true }), '\n')
            else
                local visible, reason = talent_visibility(
                    fixture.talent or {},
                    fixture.category or {},
                    fixture.blacklist_talent or {}
                )
                io.stdout:write(json.encode({
                    ok = true,
                    protocol_version = PROTOCOL_VERSION,
                    visible = visible,
                    reason = reason,
                }, { sort_keys = true }), '\n')
            end
            io.stdout:flush()
        end
    end
    os.exit(0)
end

require 'tip.engine'
local descriptions = require 'tome_descriptions'
local Actor = require 'mod.class.Actor'
local Combat = require 'mod.class.interface.Combat'
local ActorTalents = require 'engine.interface.ActorTalents'
local Talents = _G.Talents

local function reply(payload)
    io.stdout:write(json.encode(payload, { sort_keys = true }), '\n')
    io.stdout:flush()
end

local function fail(message, code)
    reply({ ok = false, protocol_version = PROTOCOL_VERSION, error = tostring(message), code = code })
end

local function engine_identity()
    local jit_ok, jit = pcall(require, 'jit')
    local count = 0
    for _ in pairs(Actor.talents_def or {}) do count = count + 1 end
    return {
        version = tip.version,
        git_tag = tip.git_tag,
        lua_version = _VERSION,
        luajit_version = jit_ok and jit and jit.version or nil,
        talent_count = count,
    }
end

local function result_summary(result)
    if type(result) ~= 'table' then return nil end
    return {
        id = result.id,
        name = result.name,
        description = result.description,
        mastery = result.mastery,
        raw_level = result.raw_level,
        effective_level = result.effective_level,
        warnings = result.warnings,
    }
end

local function render_recorded(tid, opts)
    local def = Actor.talents_def[tid]
    if not def then return { ok = false, error = 'unknown talent: ' .. tid } end
    local original_info = def.info
    local trace_result

    def.info = function(self, t)
        trace_result = trace.run({
            combat = Combat,
            actor_class = Actor,
            actor = game.player,
            actor_talents = ActorTalents,
            globals = _G,
            talents = Talents,
            main_env = Talents and Talents.main_env,
        }, function()
            return original_info(self, t)
        end)
        if not trace_result.ok then
            error(trace_result.error or 'info failed', 0)
        end
        return trace_result.result
    end

    local ok, result, err = pcall(descriptions.describe, tid, opts)
    def.info = original_info

    return {
        ok = ok and result ~= nil,
        talent = ok and result_summary(result) or nil,
        error = (not ok) and tostring(result) or (not result and tostring(err) or nil),
        events = trace_result or { calls = {}, observations = {}, formats = {} },
    }
end

local function render_plain(tid, opts)
    local ok, result, err = pcall(descriptions.describe, tid, opts)
    return {
        ok = ok and result ~= nil,
        talent = ok and result_summary(result) or nil,
        error = (not ok) and tostring(result) or (not result and tostring(err) or nil),
    }
end

local function context_opts(context, key)
    return {
        mastery = context.mastery,
        raw_level = context.raw_level,
        effective_level = context.effective_level,
        player = context.player,
        derived = context.derived,
        context_key = key,
    }
end

local function apply_referenced_talents(context)
    local saved = {}
    for id, level in pairs(context.talents or {}) do
        saved[#saved + 1] = {
            id = id,
            present = game.player.talents[id] ~= nil,
            value = game.player.talents[id],
        }
        game.player.talents[id] = level
    end
    return function()
        for i = #saved, 1, -1 do
            local item = saved[i]
            game.player.talents[item.id] = item.present and item.value or nil
        end
    end
end

local function handle_extract(req)
    local tid = tostring(req.talent or ''):upper()
    local contexts = req.contexts or {}
    local out = {
        ok = true,
        protocol_version = PROTOCOL_VERSION,
        talent_id = tid,
        contexts = {},
    }
    local deterministic_pairs = req.deterministic_pairs == true
    for _, context in ipairs(contexts) do
        local record_opts = context_opts(context, context.record_key)
        local plain_opts = context_opts(context, context.plain_key)
        local restore = apply_referenced_talents(context)
        local ok, record, plain = pcall(function()
            return with_sorted_pairs(deterministic_pairs, function()
                local recorded = render_recorded(tid, record_opts)
                local rendered_plain = render_plain(tid, plain_opts)
                return recorded, rendered_plain
            end)
        end)
        restore()
        if not ok then
            record = { ok = false, error = tostring(record) }
            plain = { ok = false, error = tostring(record) }
        end
        out.contexts[#out.contexts + 1] = {
            context_id = context.context_id,
            record = record,
            plain = plain,
        }
    end
    reply(out)
end

local function handle_meta(req)
    local talents = {}
    for _, id in ipairs(req.ids or {}) do
        local t = Actor.talents_def[id]
        local type_name = t and t.type and t.type[1] or nil
        local category = type_name and (Actor.talents_types_def or {})[type_name] or nil
        local source_kind, addon_id = talent_source(t, category)
        talents[#talents + 1] = {
            id = id,
            exists = t ~= nil,
            name = t and t.name or nil,
            hide = t and t.hide or nil,
            type = type_name,
            source = t ~= nil and source_kind or nil,
            addon_id = addon_id,
            dlc = t and t._dlc or nil,
        }
    end
    reply({ ok = true, protocol_version = PROTOCOL_VERSION, talents = talents })
end

local function handle_enumerate(req)
    local talents = enumerate_candidates(
        Actor.talents_def,
        Actor.talents_types_def or {},
        BLACKLIST_TALENT
    )
    reply({
        ok = true,
        protocol_version = PROTOCOL_VERSION,
        total = #talents,
        talents = talents,
    })
end

io.stdout:write('READY\n')
io.stdout:flush()

for line in io.stdin:lines() do
    if line:match('%S') then
        local decoded_ok, req = pcall(json.decode, line)
        if not decoded_ok or type(req) ~= 'table' then
            fail(decoded_ok and 'request must be a JSON object' or req, 'bad_request')
        else
            local op = req.op
            local ok, err = pcall(function()
                if op == 'hello' then
                    reply({
                        ok = true,
                        protocol_version = PROTOCOL_VERSION,
                        engine = engine_identity(),
                        operations = { 'hello', 'extract', 'talent_meta', 'enumerate', 'shutdown' },
                    })
                elseif op == 'talent_meta' then
                    handle_meta(req)
                elseif op == 'enumerate' then
                    handle_enumerate(req)
                elseif op == 'extract' then
                    handle_extract(req)
                elseif op == 'shutdown' then
                    reply({ ok = true, protocol_version = PROTOCOL_VERSION, stopped = true })
                    os.exit(0)
                else
                    fail('unknown operation: ' .. tostring(op), 'unknown_op')
                end
            end)
            if not ok then
                fail(err, 'probe_error')
            end
        end
    end
end
