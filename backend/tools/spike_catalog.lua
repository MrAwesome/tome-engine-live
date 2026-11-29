-- Generate backend/fixtures/catalog.json from a live engine.
--
-- Run from backend/.runtime after prepare_runtime() has built the symlink tree:
--
--   cd backend/.runtime
--   TOME_VERSION=1.7.6 TOME_BACKEND="$PWD/../lua" \
--     CATALOG_OUT="$PWD/../fixtures/catalog.json" \
--     luajit ../tools/spike_catalog.lua
--
-- The spike pins generatedAt unless TOME_CATALOG_GENERATED_AT is set so two
-- runs are byte-identical; the production endpoint supplies the real clock.

local backend = assert(os.getenv('TOME_BACKEND'), 'TOME_BACKEND is not set')
package.path = backend .. '/?.lua;' .. backend .. '/lib/?.lua;' .. package.path

local json = require 'lib.json4lua.json.json'

local SPIKE_GENERATED_AT = '2026-11-29T00:00:00Z'
local generated_at = os.getenv('TOME_CATALOG_GENERATED_AT')
if not generated_at or generated_at == '' then generated_at = SPIKE_GENERATED_AT end

local catalog = require 'builder_catalog'
local data = catalog.handle{ generated_at = generated_at }

-- json4lua encodes an empty Lua table as `[]`, which is wrong for the required
-- empty maps (stats, talents, ...).  builder_catalog tags maps with
-- `__jsontype = "object"`; this small encoder respects the tag and sorts keys
-- so repeated runs are byte-identical.
local function is_object(value)
    local mt = getmetatable(value)
    return type(mt) == 'table' and mt.__jsontype == 'object'
end

local function array_length(value)
    if is_object(value) then return nil end
    local max = 0
    for key in pairs(value) do
        if type(key) ~= 'number' or key < 1 or math.floor(key) ~= key then return nil end
        if key > max then max = key end
    end
    return max
end

local function sorted_keys(value)
    local keys = {}
    for key in pairs(value) do keys[#keys + 1] = key end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    return keys
end

local function number_text(value)
    if math.floor(value) == value then return string.format('%d', value) end
    return tostring(value)
end

local encode

local function encode_scalar(value)
    local kind = type(value)
    if kind == 'string' then return json.encode(value) end
    if kind == 'number' then return number_text(value) end
    if kind == 'boolean' then return tostring(value) end
    error('cannot encode ' .. kind)
end

encode = function(value, depth)
    local indent = string.rep('  ', depth)
    local inner = string.rep('  ', depth + 1)

    if type(value) ~= 'table' then return encode_scalar(value) end

    local length = array_length(value)
    if length ~= nil then
        if length == 0 then return '[]' end
        local parts = {}
        for index = 1, length do parts[index] = inner .. encode(value[index], depth + 1) end
        return '[\n' .. table.concat(parts, ',\n') .. '\n' .. indent .. ']'
    end

    local keys = sorted_keys(value)
    if #keys == 0 then return '{}' end
    local parts = {}
    for _, key in ipairs(keys) do
        parts[#parts + 1] = inner .. json.encode(tostring(key)) .. ': ' .. encode(value[key], depth + 1)
    end
    return '{\n' .. table.concat(parts, ',\n') .. '\n' .. indent .. '}'
end

local output = encode(data, 0) .. '\n'
local path = os.getenv('CATALOG_OUT')
if path and path ~= '' then
    local file = assert(io.open(path, 'w'))
    file:write(output)
    file:close()
else
    io.stdout:write(output)
end

io.stderr:write(string.format(
    'catalog: %d campaigns, %d races, %d classes, %d categories, %d talents, %d prodigies\n',
    #data.campaigns, #data.races, #data.classes, #data.categories, #data.talents, #data.prodigies))
