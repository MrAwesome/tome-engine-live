-- Builder catalog spike.
--
-- Enumerates the ToME birth descriptors, talent types, talents, and prodigies
-- that the builder UI needs.  This is deliberately data-only: no rendering or
-- character state, so it can be regenerated as a fixture and promoted by the
-- production catalog endpoint later.
--
-- Worker contract: the `builder_catalog` op maps to this module.  `handle(req)`
-- returns the Catalog table from docs/builder-contract.md without an `ok` key;
-- the worker adds the envelope.

require 'tip.engine'

local Birther = require 'engine.Birther'
local ActorTalents = require 'engine.interface.ActorTalents'
local Actor = require 'mod.class.Actor'

local M = {}

-- json4lua cannot distinguish an empty table from an empty object.  Tag maps
-- with this metatable so the fixture generator can emit `{}` for empty maps
-- while leaving arrays as `[]`.
local OBJECT_MT = { __jsontype = 'object' }

local function map(t)
    return setmetatable(t or {}, OBJECT_MT)
end

local function sorted_keys(t)
    local keys = {}
    for k in pairs(t) do keys[#keys + 1] = k end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    return keys
end

local function number_map(source)
    local result = map()
    if type(source) ~= 'table' then return result end
    for _, key in ipairs(sorted_keys(source)) do
        local value = source[key]
        if type(value) == 'number' then result[key] = value end
    end
    return result
end

local STAT_KEYS = { str = true, dex = true, mag = true, wil = true, cun = true, con = true, lck = true }

local function stat_map(source)
    local result = map()
    if type(source) ~= 'table' then return result end
    for _, key in ipairs(sorted_keys(source)) do
        local value = source[key]
        if STAT_KEYS[key] and type(value) == 'number' then result[key] = value end
    end
    return result
end

local function talent_map(source)
    local result = map()
    if type(source) ~= 'table' then return result end
    for _, key in ipairs(sorted_keys(source)) do
        local value = source[key]
        if type(value) == 'number' then result[key] = value end
    end
    return result
end

-- Birth descriptors store `{known, mastery_bonus}`.  getTalentTypeMastery()
-- adds one to the stored bonus, so emit the effective multiplier.
local function talents_types_map(source)
    local result = map()
    if type(source) ~= 'table' then return result end
    for _, key in ipairs(sorted_keys(source)) do
        local value = source[key]
        if type(value) == 'table' then
            result[key] = map{
                known = value[1] == true,
                mastery = 1 + (tonumber(value[2]) or 0),
            }
        end
    end
    return result
end

local function descriptor_choices_map(source)
    local result = map()
    if type(source) ~= 'table' then return result end
    for _, step in ipairs(sorted_keys(source)) do
        local choices = source[step]
        if type(choices) == 'table' then
            local inner = map()
            for _, key in ipairs(sorted_keys(choices)) do
                if type(choices[key]) == 'string' then inner[key] = choices[key] end
            end
            result[step] = inner
        end
    end
    return result
end

local function power_source_map(source)
    if type(source) ~= 'table' then return nil end
    local result = map()
    for _, key in ipairs(sorted_keys(source)) do
        if type(source[key]) == 'boolean' then result[key] = source[key] end
    end
    return result
end

local function descriptors(kind)
    local list = Birther.birth_descriptor_def[kind]
    if type(list) ~= 'table' then return {} end
    return list
end

local function descriptor_choices(kind, name)
    for _, desc in ipairs(descriptors(kind)) do
        if desc.name == name then return desc.descriptor_choices end
    end
    return nil
end

-- Return subrace/subclass names for one parent descriptor.  `__ALL__` is a
-- default rule; explicit entries override it.
local function choice_names(parent, step, all_names)
    local choices = parent.descriptor_choices and parent.descriptor_choices[step]
    if type(choices) ~= 'table' then return {} end

    local result, seen = {}, {}
    local default_allow = choices.__ALL__ == 'allow'
    if default_allow then
        for _, name in ipairs(all_names) do
            result[#result + 1] = name
            seen[name] = true
        end
    end

    for _, name in ipairs(sorted_keys(choices)) do
        if name ~= '__ALL__' then
            local value = choices[name]
            local allowed = value ~= 'disallow' and value ~= 'forbid'
            if allowed and not seen[name] then
                result[#result + 1] = name
                seen[name] = true
            elseif not allowed and seen[name] then
                for i = #result, 1, -1 do
                    if result[i] == name then table.remove(result, i) end
                end
                seen[name] = nil
            end
        end
    end
    table.sort(result)
    return result
end

local function all_names(kind)
    local names = {}
    for _, desc in ipairs(descriptors(kind)) do names[#names + 1] = desc.name end
    return names
end

local function find_desc(kind, name)
    for _, desc in ipairs(descriptors(kind)) do
        if desc.name == name then return desc end
    end
    return nil
end

local function birth_choice(desc)
    local result = map{
        name = desc.name,
        stats = stat_map(desc.stats),
        inc_stats = stat_map(desc.inc_stats),
        talents = talent_map(desc.talents),
        talents_types = talents_types_map(desc.talents_types),
        unlockable_talents_types = talents_types_map(desc.unlockable_talents_types),
        undead = desc.undead == true,
    }
    local power = power_source_map(desc.power_source)
    if power then result.power_source = power end
    if type(desc.descriptor_choices) == 'table' then
        result.descriptorChoices = descriptor_choices_map(desc.descriptor_choices)
    end
    return result
end

local function birth_group(kind, sub_kind, step, field)
    local names = all_names(sub_kind)
    local result = {}
    for _, parent in ipairs(descriptors(kind)) do
        local children = {}
        for _, name in ipairs(choice_names(parent, step, names)) do
            local child = find_desc(sub_kind, name)
            if child then children[#children + 1] = birth_choice(child) end
        end
        table.sort(children, function(a, b) return a.name < b.name end)
        local entry = map{ name = parent.name }
        entry[field] = children
        result[#result + 1] = entry
    end
    table.sort(result, function(a, b) return a.name < b.name end)
    return result
end

local function campaign_names()
    local names = {}
    for _, desc in ipairs(descriptors('world')) do
        if desc.name == "Maj'Eyal" or desc.name == 'Orcs' then names[#names + 1] = desc.name end
    end
    table.sort(names)
    return names
end

local function names_of(kind)
    local result = {}
    for _, desc in ipairs(descriptors(kind)) do result[#result + 1] = desc.name end
    return result
end

local function build_campaigns()
    local difficulties = names_of('difficulty')
    local permadeaths = names_of('permadeath')
    local campaigns = {}
    for _, name in ipairs(campaign_names()) do
        campaigns[#campaigns + 1] = map{
            id = name,
            displayName = name,
            difficulties = difficulties,
            permadeaths = permadeaths,
            -- `selection_default` is false without a saved profile; the
            -- builder's default is the base campaign.
            isDefault = name == "Maj'Eyal",
        }
    end
    table.sort(campaigns, function(a, b) return a.id < b.id end)
    return campaigns
end

local SOURCE_ORDER = {
    'class', 'race', 'optional-escort', 'optional-quest',
    'optional-prodigy', 'optional-trainer', 'optional-campaign',
}

local function source_kinds(set)
    local result = {}
    for _, kind in ipairs(SOURCE_ORDER) do
        if set[kind] then result[#result + 1] = kind end
    end
    return result
end

local function collect_category_uses()
    local class_use, race_use = {}, {}
    local masteries = {}

    local function add_masteries(source, target)
        if type(source) ~= 'table' then return end
        for category, entry in pairs(source) do
            if type(category) == 'string' and type(entry) == 'table' then
                target[category] = target[category] or { [1.0] = true }
                target[category][1 + (tonumber(entry[2]) or 0)] = true
            end
        end
    end

    local function scan(kind, target)
        for _, desc in ipairs(descriptors(kind)) do
            for _, field in ipairs{ 'talents_types', 'unlockable_talents_types' } do
                local types = desc[field]
                if type(types) == 'table' then
                    for category in pairs(types) do
                        if type(category) == 'string' then target[category] = true end
                    end
                    add_masteries(types, masteries)
                end
            end
        end
    end

    scan('class', class_use)
    scan('subclass', class_use)
    scan('race', race_use)
    scan('subrace', race_use)
    return class_use, race_use, masteries
end

local function mastery_list(set)
    local result = {}
    for value in pairs(set or { [1.0] = true }) do result[#result + 1] = value end
    table.sort(result)
    return result
end

local function build_categories()
    local class_use, race_use, masteries = collect_category_uses()

    local categories, category_by_id = {}, {}
    for _, cat in ipairs(ActorTalents.talents_types_def) do
        local id = cat.type
        if type(id) == 'string' and not category_by_id[id] then
            local kinds = {}
            if class_use[id] then kinds.class = true end
            if race_use[id] then kinds.race = true end
            if id:match('^uber/') then kinds['optional-prodigy'] = true end

            local entry = map{
                id = id,
                name = cat.name or id,
                type = cat.category or id:gsub('/.*', ''),
                generic = cat.generic == true,
                description = cat.description or '',
                talentIds = {},
                -- Descriptor masteries are global per category; the builder can
                -- narrow them per character later.
                commonMasteries = mastery_list(masteries[id]),
                sourceKinds = source_kinds(kinds),
            }
            if type(cat.min_lev) == 'number' then entry.min_lev = cat.min_lev end
            categories[#categories + 1] = entry
            category_by_id[id] = entry
        end
    end

    for _, cat in ipairs(ActorTalents.talents_types_def) do
        local entry = cat.type and category_by_id[cat.type]
        if entry and type(cat.talents) == 'table' then
            for _, talent in ipairs(cat.talents) do
                entry.talentIds[#entry.talentIds + 1] = talent
            end
        end
    end

    -- Keep the engine's definition order.  `ActorTalents.talents_types_def`
    -- is the order the in-game level-up and character sheets show, and each
    -- category's `talents` array is its talent registration order.
    for _, entry in ipairs(categories) do
        for index, talent in ipairs(entry.talentIds) do entry.talentIds[index] = talent.id end
    end
    return categories, category_by_id
end

-- Mirrors tome_descriptions.shouldSkipTalent(): the catalog's talent set is
-- the same index the description service exposes, so counts stay comparable.
local BLACKLIST_TALENT = {
    T_SHERTUL_FORTRESS_GETOUT = true,
    T_SHERTUL_FORTRESS_BEAM = true,
    T_SHERTUL_FORTRESS_ORBIT = true,
    T_GLOBAL_CD = true,
}

local function skip_talent(t)
    if BLACKLIST_TALENT[t.id] then return true end
    if t.hide == 'always' and t.id ~= 'T_ATTACK' then return true end
    if t.is_inscription and t.id:match('.+_[2-9]') then return true end
    if t.hide == true and t.type[1]:starts('psionic/') and t.autolearn_mindslayer then return true end
    return false
end

local function image_of(t)
    if type(t.image) ~= 'string' then return nil end
    return (t.image:gsub('^talents/', ''))
end

local function build_talents(category_by_id)
    local talents = {}
    for tid, t in pairs(ActorTalents.talents_def) do
        if not skip_talent(t) then
            local cat = category_by_id[t.type[1]]
            local cat_def = ActorTalents.talents_types_def[t.type[1]]
            local kinds = {}
            if cat then for _, kind in ipairs(cat.sourceKinds) do kinds[kind] = true end end
            local entry = map{
                id = tid,
                name = t.name,
                categoryId = t.type[1],
                tier = t.type[2] or 1,
                points = t.points or 1,
                generic = cat and cat.generic == true or false,
                hidden = (t.hide == true or t.hide == 'always' or (cat_def ~= nil and cat_def.hide == true)),
                sourceKinds = source_kinds(kinds),
            }
            local image = image_of(t)
            if image then entry.image = image end
            -- Mirrors the in-game `TalentTrees` 4-column layout: this talent
            -- ends its row, so the next one starts at column 1.
            if t.levelup_screen_break_line == true then
                entry.levelup_screen_break_line = true
            end
            -- Absolute unlearn rule; serialized like the description API.
            if t.no_unlearn_last == true then
                entry.no_unlearn_last = true
            end
            talents[#talents + 1] = entry
        end
    end
    table.sort(talents, function(a, b) return a.id < b.id end)
    return talents
end

-- Prodigy descriptions are rendered once into an immutable catalog.  The live
-- description service replaces player.getStat() with the spoiler stat_power
-- value, which would make the catalog depend on request context (and differ
-- from the T0.4 spike).  Render against a fixed baseline actor instead.
local catalog_player
local function get_catalog_player()
    if not catalog_player then
        catalog_player = Actor.new{
            body = {
                INVEN = 1000,
                QS_MAINHAND = 1, QS_OFFHAND = 1, MAINHAND = 1, OFFHAND = 1,
                FINGER = 2, NECK = 1, LITE = 1, BODY = 1, HEAD = 1, CLOAK = 1,
                HANDS = 1, BELT = 1, FEET = 1, TOOL = 1, QUIVER = 1, QS_QUIVER = 1,
            },
            wards = {},
            preferred_paradox = 0,
        }
        catalog_player.x, catalog_player.y = 0, 0
    end
    return catalog_player
end

local function build_prodigies()
    local previous_player = game.player
    game.player = get_catalog_player()
    local ok, prodigies = pcall(function()
        local prodigies = {}
        for tid, t in pairs(ActorTalents.talents_def) do
            if t.uber == true then
                local dok, description = pcall(t.info, game.player, t)
                if not dok or type(description) ~= 'string' then description = '' end
                -- Eye of the Tiger's info iterates a hash table of per-school
                -- lines, so the order changes between processes.  Keep the
                -- leading "All ..." lines sorted; leave the trailing note alone.
                if tid == 'T_EYE_OF_THE_TIGER' then
                    local leads, rest = {}, {}
                    for line in (description .. '\n'):gmatch('(.-)\n') do
                        line = line:gsub('%s+$', '')
                        if line:match('^All ') then leads[#leads + 1] = line
                        elseif line ~= '' then rest[#rest + 1] = line end
                    end
                    table.sort(leads)
                    for _, line in ipairs(rest) do leads[#leads + 1] = line end
                    description = table.concat(leads, '\n')
                end
                local entry = map{
                    id = tid,
                    name = t.name,
                    categoryId = t.type[1],
                    description = description,
                }
                local image = image_of(t)
                if image then entry.image = image end
                if type(t.is_class_evolution) == 'string' then
                    entry.classEvolution = t.is_class_evolution
                end
                prodigies[#prodigies + 1] = entry
            end
        end
        return prodigies
    end)
    game.player = previous_player
    if not ok then error(prodigies) end
    table.sort(prodigies, function(a, b) return a.id < b.id end)
    return prodigies
end

local function djb2(value)
    local hash = 5381
    for i = 1, #value do
        hash = (hash * 33 + value:byte(i)) % 4294967296
    end
    return string.format('%08x', hash)
end

local function engine_identity()
    local dlcs = {}
    for key in pairs(tip.dlc or {}) do dlcs[#dlcs + 1] = key end
    table.sort(dlcs)
    local version = tip.version
    return map{
        version = version,
        dlcs = dlcs,
        dlcHash = djb2(version .. '\n' .. table.concat(dlcs, '\n')),
    }
end

local function generated_at(req)
    if type(req) == 'table' and type(req.generated_at) == 'string' then return req.generated_at end
    local override = os.getenv('TOME_CATALOG_GENERATED_AT')
    if override and override ~= '' then return override end
    return os.date('!%Y-%m-%dT%H:%M:%SZ')
end

function M.handle(req)
    local categories, category_by_id = build_categories()
    return map{
        schema = 1,
        engine = engine_identity(),
        generatedAt = generated_at(req),
        campaigns = build_campaigns(),
        races = birth_group('race', 'subrace', 'subrace', 'subraces'),
        classes = birth_group('class', 'subclass', 'subclass', 'subclasses'),
        categories = categories,
        talents = build_talents(category_by_id),
        prodigies = build_prodigies(),
        -- Owned by later builder tasks (escorts, quests, trainers, permanent
        -- items/actions); keep the contract shape present and empty.
        optionalCategories = {},
        permanentItems = {},
        permanentActions = {},
    }
end

M.builder_catalog = M.handle
M.object_mt = OBJECT_MT

return M
