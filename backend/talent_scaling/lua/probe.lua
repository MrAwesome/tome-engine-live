-- Long-lived Lua probe for the talent scaling extractor.
--
-- Loads the ToME engine once, prints READY, then speaks JSON lines over
-- stdin/stdout.  All engine chatter is redirected to stderr so stdout stays a
-- protocol-only channel.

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

require 'tip.engine'
local descriptions = require 'tome_descriptions'
local Actor = require 'mod.class.Actor'
local Combat = require 'mod.class.interface.Combat'
local ActorTalents = require 'engine.interface.ActorTalents'
local Talents = _G.Talents
local trace = require 'trace'

print = stderr

local PROTOCOL_VERSION = trace.PROTOCOL_VERSION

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
    for _, context in ipairs(contexts) do
        local record_opts = context_opts(context, context.record_key)
        local plain_opts = context_opts(context, context.plain_key)
        local restore = apply_referenced_talents(context)
        local ok, record, plain = pcall(function()
            local recorded = render_recorded(tid, record_opts)
            local rendered_plain = render_plain(tid, plain_opts)
            return recorded, rendered_plain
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
        talents[#talents + 1] = {
            id = id,
            exists = t ~= nil,
            name = t and t.name or nil,
            hide = t and t.hide or nil,
            type = t and t.type and t.type[1] or nil,
            source = t and t.source or nil,
        }
    end
    reply({ ok = true, protocol_version = PROTOCOL_VERSION, talents = talents })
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
                        operations = { 'hello', 'extract', 'talent_meta', 'shutdown' },
                    })
                elseif op == 'talent_meta' then
                    handle_meta(req)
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
