-- Hot Lua worker.  Reads JSON requests on stdin and writes one JSON response
-- per line on stdout.  HTTP is handled by backend/server.py; this process only
-- needs to stay alive with the ToME engine loaded.

local backend = assert(os.getenv('TOME_BACKEND'), 'TOME_BACKEND is not set')
package.path = backend .. '/?.lua;' .. backend .. '/lib/?.lua;' .. package.path

local json = require 'lib.json4lua.json.json'
local descriptions = require 'tome_descriptions'

-- Some engine code prints while handling a request.  Keep stdout reserved for
-- the line-oriented protocol.
print = function(...)
    local parts = {}
    for i = 1, select('#', ...) do parts[#parts+1] = tostring(select(i, ...)) end
    io.stderr:write(table.concat(parts, '\t') .. '\n')
end

io.stdout:write('READY\n')
io.stdout:flush()

local function reply(res)
    io.stdout:write(json.encode(res, { sort_keys = true }), '\n')
    io.stdout:flush()
end

local function fail(message, code)
    local res = { ok = false, error = tostring(message) }
    if code then res.code = code end
    reply(res)
end

-- Builder operations live in optional modules so this file stays the shared
-- dispatch surface.  A missing module (or one without a handler yet) answers
-- `not_implemented` and the worker keeps serving.
local BUILDER_MODULES = {
    builder_snapshot = 'builder_state',
    builder_catalog = 'builder_catalog',
    builder_random = 'builder_random',
    builder_presets = 'builder_presets',
}

local function run_builder(op, req)
    local module_name = BUILDER_MODULES[op]
    local loaded, mod = pcall(require, module_name)
    if not loaded then
        fail(("builder module '%s' is not available yet"):format(module_name), 'not_implemented')
        return
    end

    local handler = type(mod) == 'table' and (mod.handle or mod[op]) or nil
    if type(handler) ~= 'function' then
        fail(("%s does not implement %s yet"):format(module_name, op), 'not_implemented')
        return
    end

    local ok, result = pcall(handler, req)
    if not ok then
        fail(result, 'render_error')
    elseif type(result) ~= 'table' then
        fail(("%s returned no result"):format(module_name), 'render_error')
    elseif result.ok ~= nil then
        reply(result)
    else
        reply({ ok = true, result = result })
    end
end

for line in io.stdin:lines() do
    if line:match('%S') then
        local ok, req = pcall(json.decode, line)
        if not ok or type(req) ~= 'table' then
            fail(ok and 'request must be a JSON object' or req)
        else
            local op = req.op or req.method

            if op == 'describe' then
                local id = req.id or req.talent
                if not id then
                    fail('missing talent id')
                else
                    local opts = (req.player or req.derived or req.context_key or req.effective_level or req.raw_level or req.show_points or req.adept or req.character_name) and req or req.mastery
                    local dok, result, err = pcall(descriptions.describe, id, opts)
                    if not dok then
                        fail(result)
                    elseif not result then
                        fail(err or 'unknown talent')
                    else
                        reply({ ok = true, talent = result })
                    end
                end
            elseif op == 'describe_many' then
                local dok, results, err = pcall(descriptions.describe_many, req)
                if not dok then
                    fail(results)
                elseif not results then
                    fail(err or 'describe_many failed')
                else
                    reply({ ok = true, results = results })
                end
            elseif op == 'get' then
                local id = req.id or req.talent
                local item = id and descriptions.get(id) or nil
                if item then reply({ ok = true, talent = item }) else fail('unknown talent: ' .. tostring(id)) end
            elseif op == 'list' then
                local lok, result = pcall(descriptions.list, req)
                if lok then reply({ ok = true, talents = result }) else fail(result) end
            elseif op == 'categories' then
                reply({ ok = true, categories = descriptions.categories() })
            elseif op == 'stats' then
                reply({ ok = true, stats = descriptions.stats() })
            elseif BUILDER_MODULES[op] then
                run_builder(op, req)
            else
                fail('unknown op: ' .. tostring(op), 'not_implemented')
            end
        end
    end
end
