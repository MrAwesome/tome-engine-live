-- Build backend/talent_names.json: English and localized talent names mapped to
-- their canonical talent ids.  Run through backend/generate_talent_names.py,
-- which prepares .runtime and sets TOME_BACKEND / TOME_VERSION / TOME_OUTPUT.

local raw_loadfile = loadfile

local backend = assert(os.getenv('TOME_BACKEND'), 'TOME_BACKEND is not set')
package.path = backend .. '/?.lua;' .. backend .. '/lib/?.lua;' .. package.path

local json = require 'lib.json4lua.json.json'

-- tip.engine and the ToME data print a lot while loading.  Keep stdout clean.
print = function(...)
    local parts = {}
    for i = 1, select('#', ...) do parts[#parts+1] = tostring(select(i, ...)) end
    io.stderr:write(table.concat(parts, '\t') .. '\n')
end

local descriptions = require 'tome_descriptions'

local version = assert(tip.version, 'TOME_VERSION is not set')
local output = assert(os.getenv('TOME_OUTPUT'), 'TOME_OUTPUT is not set')

-- Locale load order mirrors engine/init.lua, engine/Module.lua, and the addon
-- loader: engine strings, module strings, then each DLC in versions[] order.
local locale_dirs = {
    version .. '/engine/../data/locales/engine',
    version .. '/data/locales',
}
local addon_keys = {}
for _, key in ipairs(versions[version] or {}) do
    addon_keys[#addon_keys + 1] = key
    local short = key:sub(1, assert(key:find('-[^-]*$')) - 1)
    locale_dirs[#locale_dirs + 1] = version .. '/data-' .. short .. '/locales'
end

local function list_locale_codes(dir)
    local codes = {}
    local pipe = io.popen(("ls -1 '%s'/*.lua 2>/dev/null"):format(dir))
    if pipe then
        for path in pipe:lines() do
            local code = path:match('([^/]+)%.lua$')
            if code and code ~= 'test_TEST' then codes[code] = true end
        end
        pipe:close()
    end
    return codes
end

local code_set = {}
for _, dir in ipairs(locale_dirs) do
    for code in pairs(list_locale_codes(dir)) do code_set[code] = true end
end
local languages = { 'en' }
for code in pairs(code_set) do languages[#languages + 1] = code end
table.sort(languages, function(a, b)
    if a == 'en' then return true end
    if b == 'en' then return false end
    return a < b
end)

local function load_locale(store, path)
    local function set(src, dst, tag)
        tag = tag or 'nil'
        store[tag] = store[tag] or {}
        store['nil'] = store['nil'] or {}
        store[tag][src] = dst
        store['nil'][src] = dst
    end

    local env = setmetatable({
        locale = function() end,
        section = function() end,
        t = function(src, dst, tag) set(src, dst, tag) end,
        setFlag = function() end,
        forceFontPackage = function() end,
    }, { __index = _G })

    local f = assert(raw_loadfile(path), 'could not load locale file: ' .. path)
    setfenv(f, env)
    f()
end

-- Same lookup as engine.I18N.get(): tagged value first, then the nil-tag
-- fallback.
local function lookup(store, src, tag)
    local tagged = store[tag]
    if tagged and tagged[src] then return tagged[src] end
    local fallback = store['nil']
    if fallback and fallback[src] then return fallback[src] end
    return nil
end

local function strip_markup(name)
    if not name then return nil end
    return (name:gsub('#[%u_][%u%d_]*#', ''))
end

local evolution_templates = {
    ['Class Evolution'] = '#LIGHT_STEEL_BLUE#%s (Class Evolution)',
    ['Race Evolution'] = '#SANDY_BROWN#%s (Race Evolution)',
}

local function split_evolution(clean_name)
    local base, kind = clean_name:match('^(.-) %((Class Evolution)%)$')
    if not base then
        base, kind = clean_name:match('^(.-) %((Race Evolution)%)$')
    end
    return base, kind
end

local function translate_name(store, clean_name, base_name, kind)
    local source = base_name or clean_name
    local translated = lookup(store, source, 'talent name')
    if not translated then return nil end

    translated = strip_markup(translated)
    local translated_base = kind and translated or nil
    if kind then
        local template = evolution_templates[kind]
        local localized = lookup(store, template, 'tformat') or template
        local ok, formatted = pcall(string.format, localized, translated)
        if ok then translated = formatted end
        translated = strip_markup(translated)
    end
    return translated, translated_base
end

local locale_data = {}
for _, code in ipairs(languages) do
    if code ~= 'en' then
        local store = { ['nil'] = {} }
        for _, dir in ipairs(locale_dirs) do
            local path = dir .. '/' .. code .. '.lua'
            local f = io.open(path, 'r')
            if f then
                f:close()
                load_locale(store, path)
            end
        end
        locale_data[code] = store
    end
end

local talents = descriptions.list({})
table.sort(talents, function(a, b) return a.id < b.id end)

local by_id = {}
local reverse = { en = {} }

local function add_reverse(code, name, id)
    if not name or name == '' then return end
    local names = reverse[code]
    if not names then names = {} reverse[code] = names end
    local ids = names[name]
    if not ids then ids = {} names[name] = ids end
    ids[#ids + 1] = id
end

for _, item in ipairs(talents) do
    local raw_name = item.name
    local clean_name = strip_markup(raw_name)
    local base_name, kind = split_evolution(clean_name)

    local translations = {}
    local translated_bases = {}
    for _, code in ipairs(languages) do
        if code ~= 'en' then
            local translated, translated_base = translate_name(locale_data[code], clean_name, base_name, kind)
            if translated and translated ~= '' then
                translations[code] = translated
                add_reverse(code, translated, item.id)
                if translated_base and translated_base ~= '' and translated_base ~= translated then
                    translated_bases[code] = translated_base
                end
            end
        end
    end

    by_id[item.id] = {
        name = clean_name,
        raw_name = raw_name ~= clean_name and raw_name or nil,
        translations = next(translations) and translations or nil,
    }
    add_reverse('en', clean_name, item.id)

    -- Evolution talents are shown with a "(Class/Race Evolution)" suffix.  Also
    -- accept the bare talent name.
    if base_name then
        add_reverse('en', base_name, item.id)
        for code, translated_base in pairs(translated_bases) do
            add_reverse(code, translated_base, item.id)
        end
    end
end

for _, names in pairs(reverse) do
    for _, ids in pairs(names) do table.sort(ids) end
end

local result = {
    version = version,
    languages = languages,
    talent_count = #talents,
    addons = addon_keys,
    talents = by_id,
    names = reverse,
}

local f = assert(io.open(output, 'w'))
f:write(json.encode(result, { sort_keys = true, pretty = true, indent = 2 }))
f:write('\n')
f:close()

io.stderr:write(('Wrote %s: %d talents, languages %s\n'):format(
    output, #talents, table.concat(languages, ', ')))
