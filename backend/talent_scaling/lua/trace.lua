-- Safe call recorder for the talent scaling extractor.
--
-- The recorder wraps selected outer combat primitives and observation-only
-- accessors while a single talent ``info`` call runs.  Every wrapper returns the
-- exact original value; it never returns a proxy.  Formatting is captured by
-- format_record.lua, which is installed and restored by run().
--
-- This module deliberately has no engine dependency.  probe.lua passes the
-- engine tables in, and the standalone spec can exercise the pure helpers.

local format_record = require 'format_record'

local M = {}

M.PROTOCOL_VERSION = format_record.PROTOCOL_VERSION

-- Outer primitives whose concrete calls are recorded.  Nested primitive calls
-- are still executed but only the outermost call is recorded; that keeps the
-- artifact to the call the talent actually requested.
M.PRIMITIVES = {
    "combatScale",
    "combatStatScale",
    "combatTalentScale",
    "combatLimit",
    "combatStatLimit",
    "combatTalentLimit",
    "combatTalentPhysicalDamage",
    "combatTalentSpellDamage",
    "combatTalentMindDamage",
    "combatTalentSteamDamage",
    "combatTalentStatDamage",
    "combatTalentWeaponDamage",
    "combatTalentIntervalDamage",
    "rescaleDamage",
    "rescaleCombatStats",
}

-- Observation-only accessors.  These record reads but always return the exact
-- original value.
M.ACTOR_OBSERVATIONS = {
    "getTalentLevel",
    "getTalentLevelRaw",
    "getTalentMastery",
    "getTalentRadius",
    "getTalentRange",
    "getStat",
    "getPsi",
    "getMaxPsi",
    "getParadox",
    "getMaxParadox",
    "getSteam",
    "getMaxSteam",
    "getSoul",
    "getMaxSoul",
    "getHp",
    "getLife",
    "knowTalent",
    "isTalentActive",
    "hasEffect",
    "combatPhysicalpower",
    "combatSpellpower",
    "combatMindpower",
    "combatSteampower",
}

M.GLOBAL_OBSERVATIONS = {
    "damDesc",
}

local EPSILON = 1e-9

-- JSON encoders format numbers with a limited number of significant digits.
-- A value such as combatTalentScale(t, 1, 4) at level 5 is 3.9999999999999996;
-- serialising it as 4 makes a following math.floor look like an off-by-one.
-- Keep an exact decimal spelling alongside the numeric field so correlation can
-- reproduce boundary-sensitive transforms.
local function exact_number(value)
    if type(value) == "number" and value == value and value ~= math.huge and value ~= -math.huge then
        return string.format("%.17g", value)
    end
    return nil
end

M.exact_number = exact_number

local function nearly_equal(a, b)
    if a == b then return true end
    if type(a) ~= "number" or type(b) ~= "number" then return false end
    local scale = math.max(1, math.abs(a), math.abs(b))
    return math.abs(a - b) <= EPSILON * scale
end

M.nearly_equal = nearly_equal

-- Convert engine values to JSON-safe scalars.  Talent tables become their id;
-- damage-type tables become their name/type; other tables become "table".
function M.scalarize(value)
    local kind = type(value)
    if kind == "number" then
        if value ~= value or value == math.huge or value == -math.huge then
            return tostring(value)
        end
        return value
    elseif kind == "string" or kind == "boolean" or kind == "nil" then
        return value
    elseif kind == "table" then
        if type(value.id) == "string" and value.id:sub(1, 2) == "T_" then
            return value.id
        end
        if value.name ~= nil then return tostring(value.name) end
        if value.id ~= nil then return tostring(value.id) end
        if value.type ~= nil then return tostring(value.type) end
        return "table"
    end
    return tostring(value)
end

local function args_to_json(argc, ...)
    local out = {}
    for i = 1, argc do
        local value = select(i, ...)
        if value == nil then
            out[i] = { __nil = true }
        else
            out[i] = M.scalarize(value)
        end
    end
    return out
end

local function caller_info()
    -- caller_info() is one frame below the wrapper; skip the wrapper and the
    -- engine's newTalent info closure so the location points at talent source.
    local info = debug.getinfo(3, "Sl") or debug.getinfo(2, "Sl") or {}
    return { source = info.source, line = info.currentline }
end

local TRANSFORMS = {
    identity = function(v) return v end,
    mul10 = function(v) return v * 10 end,
    div10 = function(v) return v / 10 end,
    mul100 = function(v) return v * 100 end,
    div100 = function(v) return v / 100 end,
    mul1000 = function(v) return v * 1000 end,
    div1000 = function(v) return v / 1000 end,
    floor = function(v) return math.floor(v) end,
    ceil = function(v) return math.ceil(v) end,
    round = function(v) return math.floor(v + 0.5) end,
    neg = function(v) return -v end,
}

M.TRANSFORMS = TRANSFORMS

function M.apply_transform(name, value)
    local fn = TRANSFORMS[name]
    if not fn then return nil end
    return fn(value)
end

-- Return every named transform that maps ``call_result`` to ``arg_value``.
function M.infer_transform(call_result, arg_value)
    local matches = {}
    if type(call_result) ~= "number" or type(arg_value) ~= "number" then
        return matches
    end
    for name, fn in pairs(TRANSFORMS) do
        local ok, value = pcall(fn, call_result)
        if ok and nearly_equal(value, arg_value) then
            matches[#matches + 1] = name
        end
    end
    table.sort(matches)
    return matches
end

local function patch_target(state, target, name, kind)
    if type(target) ~= "table" then return end
    local original = rawget(target, name)
    if type(original) ~= "function" then return end
    if state.seen[target] and state.seen[target][name] then return end
    state.seen[target] = state.seen[target] or {}
    state.seen[target][name] = true

    local wrapper
    if kind == "primitive" then
        wrapper = function(self, ...)
            local argc = select('#', ...)
            state.session.depth = state.session.depth + 1
            local results = { pcall(original, self, ...) }
            state.session.depth = state.session.depth - 1
            if not results[1] then
                error(results[2], 0)
            end
            local result = results[2]
            if state.session.active and state.session.depth == 0 then
                local ok, encoded = pcall(args_to_json, argc, ...)
                state.session.calls[#state.session.calls + 1] = {
                    ordinal = #state.session.calls + 1,
                    fn = name,
                    argc = argc,
                    args = ok and encoded or {},
                    result = M.scalarize(result),
                    result_exact = exact_number(result),
                    caller = caller_info(),
                }
            end
            return result
        end
    else
        wrapper = function(self, ...)
            local argc = select('#', ...)
            local session = state.session
            local frame
            if session.active then
                frame = {
                    depth = #session.frames + 1,
                    parent_frame = session.frames[#session.frames],
                    children = {},
                }
                session.frames[#session.frames + 1] = frame
            end
            local results = { pcall(original, self, ...) }
            if frame then
                -- Pop before re-raising so a failed render cannot leak depth.
                session.frames[#session.frames] = nil
            end
            if not results[1] then
                error(results[2], 0)
            end
            local result = results[2]
            if frame then
                local ok, encoded = pcall(args_to_json, argc, ...)
                local observation = {
                    ordinal = #session.observations + 1,
                    fn = name,
                    argc = argc,
                    args = ok and encoded or {},
                    result = M.scalarize(result),
                    result_exact = exact_number(result),
                    caller = caller_info(),
                    depth = frame.depth,
                    parent = nil,
                }
                if frame.parent_frame then
                    local children = frame.parent_frame.children
                    children[#children + 1] = observation
                    observation.parent = frame.parent_frame.ordinal
                end
                frame.ordinal = observation.ordinal
                for _, child in ipairs(frame.children) do
                    child.parent = frame.ordinal
                end
                session.observations[#session.observations + 1] = observation
            end
            return result
        end
    end

    target[name] = wrapper
    state.restores[#state.restores + 1] = { target = target, name = name, original = original }
end

local function patch_many(state, target, names, kind)
    for _, name in ipairs(names) do
        patch_target(state, target, name, kind)
    end
end

-- Run ``fn`` with recording enabled.  ``opts`` accepts engine tables:
--   combat, actor_class, actor, actor_talents, globals, talents, main_env
-- Returns a JSON-safe result table with calls/observations/formats.  All
-- wrappers and the formatter are restored before returning, including errors.
function M.run(opts, fn)
    opts = opts or {}
    local session = {
        active = true,
        depth = 0,
        frames = {},
        calls = {},
        observations = {},
    }
    local state = {
        session = session,
        seen = {},
        restores = {},
    }

    local format_state = format_record.install(opts.tformat_original)
    session.formats = format_state.events

    patch_many(state, opts.combat, M.PRIMITIVES, "primitive")
    patch_many(state, opts.actor_class, M.PRIMITIVES, "primitive")
    patch_many(state, opts.actor, M.ACTOR_OBSERVATIONS, "observation")
    patch_many(state, opts.actor_talents, M.ACTOR_OBSERVATIONS, "observation")
    patch_many(state, opts.actor_class, M.ACTOR_OBSERVATIONS, "observation")
    patch_many(state, opts.globals, M.GLOBAL_OBSERVATIONS, "observation")
    patch_many(state, opts.talents, M.GLOBAL_OBSERVATIONS, "observation")
    patch_many(state, opts.main_env, M.GLOBAL_OBSERVATIONS, "observation")

    local ok, result = pcall(fn)
    session.active = false

    format_record.restore(format_state)
    for i = #state.restores, 1, -1 do
        local item = state.restores[i]
        item.target[item.name] = item.original
    end

    return {
        ok = ok,
        result = ok and result or nil,
        error = ok and nil or tostring(result),
        calls = session.calls,
        observations = session.observations,
        formats = session.formats,
    }
end

return M
