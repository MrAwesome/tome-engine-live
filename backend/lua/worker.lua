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

local function fail(message)
    reply({ ok = false, error = tostring(message) })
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
                    local opts = (req.player or req.derived or req.context_key or req.effective_level or req.raw_level or req.show_points or req.adept) and req or req.mastery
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
            else
                fail('unknown op: ' .. tostring(op))
            end
        end
    end
end
