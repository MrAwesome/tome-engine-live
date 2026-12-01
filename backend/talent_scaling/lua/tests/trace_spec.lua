-- Standalone spec for format_record.lua and trace.lua.
--
-- Run without the engine:
--   luajit backend/talent_scaling/lua/tests/trace_spec.lua
--
-- Exits non-zero when an assertion fails so the Python unittest suite can gate
-- on it.

local here = (arg and arg[0] or ''):match('^(.*)/[^/]+$') or '.'
local lua_dir = here .. '/..'
package.path = lua_dir .. '/?.lua;' .. package.path

if not string.tformat then string.tformat = string.format end

local format_record = require 'format_record'
local trace = require 'trace'
local probe = require 'probe'

local passed, failed = 0, 0
local function test(name, fn)
    local ok, err = pcall(fn)
    if ok then
        passed = passed + 1
    else
        failed = failed + 1
        io.stderr:write(('FAIL %s: %s\n'):format(name, tostring(err)))
    end
end

local function eq(actual, expected, label)
    if actual ~= expected then
        error(('%s: expected %q, got %q'):format(label or 'value', tostring(expected), tostring(actual)), 2)
    end
end

local function truthy(value, label)
    if not value then error((label or 'value') .. ' is not truthy', 2) end
end

local function contains(list, value)
    for _, item in ipairs(list) do if item == value then return true end end
    return false
end

local function plain_format(fmt, ...)
    return string.format(fmt, ...)
end

test('sentinel span locates %d truncation', function()
    local result = format_record.probe(plain_format, '%d%% damage', { 12.9 }, 1)
    eq(result.text, '12% damage')
    eq(result.spans[1].unique, true)
    eq(result.spans[1].token, '12')
    eq(result.spans[1].start, 1)
    eq(result.spans[1].finish, 2)
end)

test('probe records each slot directive for display verification', function()
    local result = format_record.probe(plain_format, '%d%% and %0.2f', { 12.9, 3.14159 }, 2)
    eq(result.spans[1].directive, '%d')
    eq(result.spans[1].conversion, 'd')
    eq(result.spans[2].directive, '%0.2f')
    eq(result.spans[2].conversion, 'f')
end)

test('sentinel span locates %0.2f with zero padding', function()
    local result = format_record.probe(plain_format, 'deal %0.2f fire', { 3.14159 }, 1)
    eq(result.text, 'deal 3.14 fire')
    eq(result.spans[1].unique, true)
    eq(result.spans[1].token, '3.14')
end)

test('directive layout locates repeated digits exactly', function()
    local result = format_record.probe(plain_format, '6 apples and %d pears', { 60 }, 1)
    eq(result.text, '6 apples and 60 pears')
    eq(result.spans[1].unique, true)
    eq(result.spans[1].token, '60')
    eq(result.spans[1].start, 14)
    eq(result.spans[1].finish, 15)
end)

test('repeated original segment is allowed when sentinel is unique', function()
    local result = format_record.probe(plain_format, '6 apples and %d pears', { 6 }, 1)
    eq(result.text, '6 apples and 6 pears')
    eq(result.spans[1].token, '6')
    eq(result.spans[1].unique, true)
    eq(result.spans[1].start, 14)
    eq(result.spans[1].finish, 14)
end)

test('duplicate original segments are allowed', function()
    local result = format_record.probe(plain_format, '%d%% armour and %d%% hardiness', { 3, 3 }, 2)
    eq(result.text, '3% armour and 3% hardiness')
    eq(result.spans[1].token, '3')
    eq(result.spans[2].token, '3')
    eq(result.spans[1].unique, true)
    eq(result.spans[2].unique, true)
end)

test('failed sentinel layout reconstruction marks span mismatch', function()
    local function coupled_formatter(fmt, a, b)
        b = b or 0
        local out = string.format(fmt, a, b)
        if a >= 910000000 and b >= 910000000 then
            return 'X' .. out .. 'Y'
        end
        return out
    end
    local result = format_record.probe(coupled_formatter, '%d %d', { 1, 2 }, 2)
    eq(result.text, '1 2')
    eq(result.spans[1].unique, false)
    eq(result.spans[1].reason, 'span_layout_mismatch')
    eq(result.spans[2].unique, false)
    eq(result.spans[2].reason, 'span_layout_mismatch')
end)

test('sentinel span handles flags and width', function()
    local result = format_record.probe(plain_format, 'signed %+d padded %05d', { 7, 42 }, 2)
    eq(result.text, 'signed +7 padded 00042')
    eq(result.spans[1].unique, true)
    eq(result.spans[1].token, '+7')
    eq(result.spans[2].unique, true)
    eq(result.spans[2].token, '00042')
end)

test('%% consumes no argument and %s is a text slot', function()
    local result = format_record.probe(plain_format, '%d%% %s', { 50, 'fire' }, 2)
    eq(result.text, '50% fire')
    eq(result.spans[1].token, '50')
    eq(result.spans[1].unique, true)
    eq(result.spans[2].kind, 'text')
    eq(result.spans[2].unique, false)
end)

test('non-unique sentinel marks ambiguous span', function()
    local function constant_formatter()
        return 'constant'
    end
    local result = format_record.probe(constant_formatter, '%d', { 5 }, 1)
    eq(result.spans[1].unique, false)
    truthy(result.spans[1].reason == 'empty_span' or result.spans[1].reason == 'ambiguous_span', 'reason')
end)

test('transform inference finds mul100 and floor', function()
    truthy(contains(trace.infer_transform(1.234, 123.4), 'mul100'), 'mul100')
    truthy(contains(trace.infer_transform(3.6, 3), 'floor'), 'floor')
    truthy(contains(trace.infer_transform(3.1, 4), 'ceil'), 'ceil')
    truthy(contains(trace.infer_transform(-5, -5), 'identity'), 'identity')
    truthy(contains(trace.infer_transform(-5, 5), 'neg'), 'neg')
end)

test('format recorder returns exact text and restores on success', function()
    local original = string.tformat
    local state = format_record.install(original)
    local text = ('%d hp'):tformat(12)
    eq(text, '12 hp')
    eq(#state.events, 1)
    eq(state.events[1].format, '%d hp')
    format_record.restore(state)
    eq(string.tformat, original)
end)

test('format recorder restores original on formatting error', function()
    local original = string.tformat
    local state = format_record.install(original)
    local ok, err = pcall(function()
        return ('%d'):tformat('not-a-number')
    end)
    eq(ok, false)
    truthy(tostring(err):find('bad argument', 1, true), 'error propagated')
    eq(string.tformat, original)
    eq(state.installed, false)
end)

test('exact_number preserves boundary-sensitive call results', function()
    eq(trace.exact_number(3.9999999999999996), '3.9999999999999996')
    eq(trace.exact_number(4), '4')
    eq(trace.exact_number('not-a-number'), nil)
end)

test('trace.run restores hooked methods on error', function()
    local combat = {
        combatTalentScale = function(self, value) return value * 2 end,
    }
    local original = combat.combatTalentScale
    local result = trace.run({ combat = combat }, function()
        combat.combatTalentScale(nil, 3)
        error('talent blew up')
    end)
    eq(result.ok, false)
    eq(combat.combatTalentScale, original)
    eq(#result.calls, 1)
    eq(result.calls[1].fn, 'combatTalentScale')
    eq(result.calls[1].result, 6)
    eq(result.calls[1].result_exact, '6')
end)

test('trace.run records observation-only values without changing them', function()
    local actor = {
        getTalentLevel = function(self, id)
            if type(id) == 'table' then id = id.id end
            return 4.5
        end,
    }
    local result = trace.run({ actor = actor }, function()
        return actor:getTalentLevel({ id = 'T_X' })
    end)
    eq(result.ok, true)
    eq(result.result, 4.5)
    eq(#result.observations, 1)
    eq(result.observations[1].args[1], 'T_X')
    eq(result.observations[1].result, 4.5)
end)

test('trace.scalarize turns talent tables into ids', function()
    eq(trace.scalarize({ id = 'T_FLAME', name = 'Flame' }), 'T_FLAME')
    eq(trace.scalarize({ name = 'fire' }), 'fire')
    eq(trace.scalarize(3.5), 3.5)
end)

test('sorted_pairs orders number, string, and boolean keys deterministically', function()
    local source = {
        [10] = 'ten',
        [2] = 'two',
        [true] = 'yes',
        [false] = 'no',
        zebra = 'z',
        alpha = 'a',
    }
    local first = {}
    for key, value in probe.sorted_pairs(source) do
        first[#first + 1] = tostring(key) .. '=' .. value
    end
    local second = {}
    for key, value in probe.sorted_pairs(source) do
        second[#second + 1] = tostring(key) .. '=' .. value
    end
    local expected = '2=two,10=ten,alpha=a,zebra=z,false=no,true=yes'
    eq(table.concat(first, ','), expected)
    eq(table.concat(second, ','), expected)
end)

test('sorted_pairs covers both boolean keys in false-then-true order', function()
    local seen = {}
    for key in probe.sorted_pairs({ [true] = 1, [false] = 0 }) do
        seen[#seen + 1] = key
    end
    eq(#seen, 2)
    eq(seen[1], false)
    eq(seen[2], true)
end)

test('with_sorted_pairs restores global pairs after a successful render', function()
    local original = pairs
    local inside
    local first, second = probe.with_sorted_pairs(true, function()
        inside = pairs
        return 'record', 'plain'
    end)
    eq(inside, probe.sorted_pairs)
    eq(pairs, original)
    eq(first, 'record')
    eq(second, 'plain')
end)

test('with_sorted_pairs restores global pairs after a failing render', function()
    local original = pairs
    local inside
    local ok, err = pcall(function()
        probe.with_sorted_pairs(true, function()
            inside = pairs
            error('render failed')
        end)
    end)
    eq(ok, false)
    truthy(tostring(err):find('render failed', 1, true), 'error propagated')
    eq(inside, probe.sorted_pairs)
    eq(pairs, original)
end)

test('with_sorted_pairs leaves the global untouched when disabled', function()
    local original = pairs
    local inside = probe.with_sorted_pairs(false, function() return pairs end)
    eq(inside, original)
    eq(pairs, original)
end)

test('nested observations record depth and parent ordinal', function()
    local actor = {}
    actor.getTalentLevelRaw = function(self, id) return 3 end
    actor.getTalentLevel = function(self, id) return self:getTalentLevelRaw(id) * 2 end
    local result = trace.run({ actor = actor }, function()
        return actor:getTalentLevel('T_X')
    end)
    eq(result.ok, true)
    eq(result.result, 6)
    eq(#result.observations, 2)
    local raw, level = result.observations[1], result.observations[2]
    eq(raw.fn, 'getTalentLevelRaw')
    eq(level.fn, 'getTalentLevel')
    eq(raw.depth, 2)
    eq(level.depth, 1)
    eq(level.parent, nil)
    eq(raw.parent, level.ordinal)
end)

test('error inside a nested observed call keeps the frame stack balanced', function()
    local fail = true
    local actor = {}
    actor.getTalentLevelRaw = function(self, id)
        if fail then
            fail = false
            error('raw boom')
        end
        return 2
    end
    actor.getTalentLevel = function(self, id) return self:getTalentLevelRaw(id) end
    local result = trace.run({ actor = actor }, function()
        local ok, err = pcall(function() return actor:getTalentLevel('T_X') end)
        eq(ok, false)
        truthy(tostring(err):find('raw boom', 1, true), 'error propagated')
        return actor:getTalentLevel('T_X')
    end)
    eq(result.ok, true)
    eq(result.result, 2)
    eq(#result.observations, 2)
    local raw, level = result.observations[1], result.observations[2]
    eq(level.depth, 1)
    eq(level.parent, nil)
    eq(raw.depth, 2)
    eq(raw.parent, level.ordinal)

    local again = trace.run({ actor = actor }, function()
        return actor:getTalentLevel('T_X')
    end)
    eq(again.ok, true)
    eq(#again.observations, 2)
    eq(again.observations[2].depth, 1)
    eq(again.observations[2].parent, nil)
end)

test('getTalentRadius and getTalentRange are wrapped', function()
    local actor = {
        getTalentRadius = function(self, t) return 3 end,
        getTalentRange = function(self, t) return 5 end,
    }
    local result = trace.run({ actor = actor }, function()
        local radius = actor:getTalentRadius({ id = 'T_X' })
        local range = actor:getTalentRange({ id = 'T_X' })
        return radius + range
    end)
    eq(result.ok, true)
    eq(result.result, 8)
    eq(#result.observations, 2)
    eq(result.observations[1].fn, 'getTalentRadius')
    eq(result.observations[1].result, 3)
    eq(result.observations[2].fn, 'getTalentRange')
    eq(result.observations[2].result, 5)
    truthy(contains(trace.ACTOR_OBSERVATIONS, 'getTalentRadius'), 'getTalentRadius listed')
    truthy(contains(trace.ACTOR_OBSERVATIONS, 'getTalentRange'), 'getTalentRange listed')
end)

print(('trace_spec: %d passed, %d failed'):format(passed, failed))
if failed > 0 then os.exit(1) end
