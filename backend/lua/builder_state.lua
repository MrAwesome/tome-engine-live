-- Builder snapshot replay spike.
--
-- Builds a throw-away actor, replays CharacterOps against it, dumps the state
-- the renderer needs, and always puts the original `game.player` back.  The
-- worker dispatches `builder_snapshot` here (see worker.lua BUILDER_MODULES).

local json = require 'lib.json4lua.json.json'
local Actor = require 'mod.class.Actor'
local ActorTalents = require 'engine.interface.ActorTalents'

local M = {}

local SCHEMA = 1

local STATS = { 'str', 'dex', 'mag', 'wil', 'cun', 'con', 'lck' }

local DAMAGE_TYPES = {
    'PHYSICAL', 'ARCANE', 'FIRE', 'COLD', 'LIGHTNING', 'ACID',
    'NATURE', 'BLIGHT', 'LIGHT', 'DARKNESS', 'MIND', 'TEMPORAL',
}

local BODY = {
    INVEN = 1000, QS_MAINHAND = 1, QS_OFFHAND = 1, MAINHAND = 1, OFFHAND = 1,
    FINGER = 2, NECK = 1, LITE = 1, BODY = 1, HEAD = 1, CLOAK = 1, HANDS = 1,
    BELT = 1, FEET = 1, TOOL = 1, QUIVER = 1, QS_QUIVER = 1,
}

local DEFAULT_STATS = {
    str = 10, dex = 10, mag = 10, wil = 10, cun = 10, con = 10, lck = 50,
}

local function copy(value)
    if type(value) ~= 'table' then return value end
    local out = {}
    for k, v in pairs(value) do out[k] = copy(v) end
    return out
end

local function sorted_keys(t)
    local keys = {}
    for key in pairs(t or {}) do keys[#keys + 1] = key end
    table.sort(keys)
    return keys
end

local function stat_id(stat)
    local def = Actor.stats_def and Actor.stats_def[stat]
    return def and def.id or stat
end

local function stat_value(values, stat)
    local def = Actor.stats_def and Actor.stats_def[stat]
    local value = def and values[def.id] or nil
    if value == nil then value = values[stat] end
    return value
end

-- Renderer / CharacterDoc stats are name-keyed, but engine getStat() indexes
-- self.stats by numeric stat id. Keep the fake actor in engine shape and only
-- convert at the snapshot boundary.
local function named_stats(values)
    local out = {}
    for _, stat in ipairs(STATS) do
        local value = stat_value(values or {}, stat)
        if value ~= nil then out[stat] = value end
    end
    return out
end

-- Small deterministic hash.  This is only a fixture/cache key; it is not a
-- substitute for the Python sha256 context_key used by HTTP.
local function hash_string(text)
    local hash = 5381
    for i = 1, #text do
        hash = (hash * 33 + text:byte(i)) % 4294967296
    end
    return string.format('%08x', hash)
end

local function is_number(value)
    return type(value) == 'number'
        and value == value
        and value ~= math.huge
        and value ~= -math.huge
end

local function number_or_nil(value)
    return is_number(value) and value or nil
end

local function call_number(actor, method, fallback)
    local fn = actor and actor[method]
    if type(fn) ~= 'function' then return fallback or 0 end
    local ok, value = pcall(fn, actor)
    if ok and is_number(value) then return value end
    return fallback or 0
end

local function talent_category(def)
    if type(def) ~= 'table' then return nil end
    local kind = def.type
    if type(kind) == 'table' then return kind[1] end
    if type(kind) == 'string' then return kind end
    return nil
end

local function engine_identity()
    local dlcs = {}
    for name in pairs(tip and tip.dlc or {}) do dlcs[#dlcs + 1] = name end
    table.sort(dlcs)
    local version = (tip and tip.version) or 'unknown'
    return {
        version = version,
        dlcs = dlcs,
        dlcHash = hash_string(version .. '\n' .. table.concat(dlcs, '\n')),
    }
end

local function new_player()
    return Actor.new {
        combat_mindcrit = 0,
        body = copy(BODY),
        wards = {},
        preferred_paradox = 0,
    }
end

local function descriptor_for(character)
    local identity = character.identity or {}
    local campaign = character.campaign or {}
    return {
        race = identity.race,
        subrace = identity.subrace,
        class = identity.class,
        subclass = identity.subclass,
        sex = identity.sex,
        world = campaign.world,
        difficulty = campaign.difficulty,
        permadeath = campaign.permadeath,
    }
end

local function pool_totals(level)
    level = math.max(1, math.floor(level or 1))
    local gained = level - 1
    local per_five = math.floor(gained / 5)
    local stats = 3 + gained * 3 + (level >= 50 and 10 or 0)
    local class = 2 + gained + per_five + (level >= 50 and 3 or 0)
    local generic = 1 + gained - per_five + (level >= 50 and 3 or 0)
    local category = (level >= 10 and 1 or 0)
        + (level >= 20 and 1 or 0)
        + (level >= 34 and 1 or 0)
        + (level >= 80 and 1 or 0)
    local prodigy = (level >= 25 and 1 or 0) + (level >= 42 and 1 or 0)
    return {
        stats = stats,
        class = class,
        generic = generic,
        category = category,
        prodigy = prodigy,
    }
end

local function initialise_base(player, character)
    local base = character.base or {}
    player.name = character.name or 'Noname'
    player.level = math.max(0, math.floor(tonumber(character.level) or 1))
    player.descriptor = descriptor_for(character)

    -- Fields a normal birth/level-up player carries. getStat() itself bounds
    -- by Actor.stats_def, but ToME actor code expects the cap and level state
    -- to exist; leaving them nil makes stat/power accessors throw.
    player.max_stat = player.max_stat or 100
    player.max_level = player.max_level or 50
    player.start_level = player.start_level or 1
    player.exp = player.exp or 0
    player.exp_mod = player.exp_mod or 1
    player.exp_worth = player.exp_worth or 1

    player.stats = player.stats or {}
    player.inc_stats = player.inc_stats or {}
    for _, stat in ipairs(STATS) do
        local id = stat_id(stat)
        player.stats[id] = (base.stats and base.stats[stat]) or DEFAULT_STATS[stat]
        player.inc_stats[id] = (base.inc_stats and base.inc_stats[stat]) or 0
        if id ~= stat then
            player.stats[stat] = nil
            player.inc_stats[stat] = nil
        end
    end

    player.talents = {}
    player.talents_types = {}
    player.talents_types_mastery = player.talents_types_mastery or {}

    local con = call_number(player, 'getCon', DEFAULT_STATS.con)
    player.max_life = 100 + player.level * 10 + con * 5
    player.life = player.max_life

    for _, id in ipairs(sorted_keys(base.talents or {})) do
        player.talents[id] = base.talents[id]
    end

    for _, category in ipairs(sorted_keys(base.talents_types or {})) do
        local entry = base.talents_types[category] or {}
        if entry.known ~= false then
            player.talents_types[category] = true
            if is_number(entry.mastery) then
                if type(player.setTalentTypeMastery) == 'function' then
                    pcall(player.setTalentTypeMastery, player, category, entry.mastery)
                else
                    player.talents_types_mastery[category] = entry.mastery - 1
                end
            end
        end
    end

    local totals = pool_totals(player.level)
    player.unused_stats = totals.stats
    player.unused_talents = totals.class
    player.unused_generics = totals.generic
    player.unused_talents_types = totals.category
    player.unused_prodigies = totals.prodigy
end

local function add_warning(warnings, code, message, extra)
    local warning = { code = code, message = message }
    if extra then
        for key, value in pairs(extra) do warning[key] = value end
    end
    warnings[#warnings + 1] = warning
end

local function learn_category(player, id, warnings, op_index)
    local def = player.talents_types_def and player.talents_types_def[id]
    if player.talents_types and player.talents_types[id] then return true end
    if not def then
        add_warning(warnings, 'category_unknown',
            ('unknown talent category %s'):format(tostring(id)),
            { opIndex = op_index, categoryId = id })
        return false
    end

    local ok = true
    if type(player.learnTalentType) == 'function' then
        ok = pcall(player.learnTalentType, player, id)
    end
    if not ok or not (player.talents_types and player.talents_types[id]) then
        player.talents_types[id] = true
        if type(def.on_learn) == 'function' then
            local called = pcall(def.on_learn, player, def)
            if not called then ok = false end
        end
    end
    if not ok then
        add_warning(warnings, 'category_on_learn_failed',
            ('on_learn failed for category %s'):format(id),
            { opIndex = op_index, categoryId = id })
    end
    return true
end

local function learn_talent(player, id, level, warnings, op_index)
    local def = player.talents_def and player.talents_def[id]
    if not def then
        add_warning(warnings, 'talent_unknown',
            ('unknown talent %s'):format(tostring(id)),
            { opIndex = op_index, talentId = id })
        return false
    end

    local requested = math.max(1, math.floor(tonumber(level) or 1))
    local before = player.talents[id] or 0
    local ok = true
    if type(player.learnTalent) == 'function' then
        local called, result = pcall(player.learnTalent, player, id, true, requested)
        ok = called and result ~= false
    end
    -- Some interfaces only learn one point when `nb` is omitted, and a few
    -- definitions reject force.  Keep the replay total deterministic.
    if ok and (player.talents[id] or 0) <= before then
        player.talents[id] = before + requested
        if before == 0 and type(def.on_learn) == 'function' then
            ok = pcall(def.on_learn, player, def)
        end
    elseif not ok then
        player.talents[id] = before + requested
        if before == 0 and type(def.on_learn) == 'function' then
            ok = pcall(def.on_learn, player, def)
        end
    end
    if not ok then
        add_warning(warnings, 'talent_on_learn_failed',
            ('on_learn failed for talent %s'):format(id),
            { opIndex = op_index, talentId = id })
    end
    return true
end

local function unlearn_talent(player, id, level, warnings, op_index)
    local def = player.talents_def and player.talents_def[id]
    local current = player.talents[id] or 0
    if current <= 0 then return false end
    local amount = level and math.max(1, math.floor(level)) or current
    if type(player.unlearnTalent) == 'function' then
        local ok = pcall(player.unlearnTalent, player, id, amount)
        if ok then return true end
    end
    player.talents[id] = math.max(0, current - amount)
    if player.talents[id] == 0 and def and type(def.on_unlearn) == 'function' then
        pcall(def.on_unlearn, player, def)
    end
    return true
end

local function set_mastery(player, id, mastery)
    if type(player.setTalentTypeMastery) == 'function' then
        pcall(player.setTalentTypeMastery, player, id, mastery)
    else
        player.talents_types_mastery[id] = mastery - 1
    end
end

local function get_mastery(player, category)
    if type(player.getTalentTypeMastery) == 'function' then
        local ok, value = pcall(player.getTalentTypeMastery, player, category)
        if ok and is_number(value) then return value end
    end
    return 1 + (player.talents_types_mastery and player.talents_types_mastery[category] or 0)
end

local function apply_op(player, op, index, warnings)
    local name = op.op
    if name == 'set_level' then
        player.level = math.max(0, math.floor(tonumber(op.level) or player.level))
        local totals = pool_totals(player.level)
        player.unused_stats = totals.stats
        player.unused_talents = totals.class
        player.unused_generics = totals.generic
        player.unused_talents_types = totals.category
        player.unused_prodigies = totals.prodigy
    elseif name == 'set_identity' then
        player.descriptor = player.descriptor or {}
        player.descriptor.race = op.race
        player.descriptor.subrace = op.subrace
        player.descriptor.class = op.class
        player.descriptor.subclass = op.subclass
        player.descriptor.sex = op.sex
    elseif name == 'set_campaign' then
        player.descriptor = player.descriptor or {}
        player.descriptor.world = op.world
        player.descriptor.difficulty = op.difficulty
        player.descriptor.permadeath = op.permadeath
    elseif name == 'set_stat' then
        local field = op.field == 'inc_stats' and 'inc_stats' or 'stats'
        local id = stat_id(op.stat)
        player[field] = player[field] or {}
        player[field][id] = op.value
        if id ~= op.stat then player[field][op.stat] = nil end
    elseif name == 'learn_category' then
        learn_category(player, op.id, warnings, index)
    elseif name == 'unlearn_category' then
        player.talents_types[op.id] = nil
        player.talents_types_mastery[op.id] = nil
    elseif name == 'reset_category' then
        for _, id in ipairs(sorted_keys(player.talents or {})) do
            local def = player.talents_def and player.talents_def[id]
            if talent_category(def) == op.id then
                unlearn_talent(player, id, nil, warnings, index)
            end
        end
        player.talents_types[op.id] = nil
        player.talents_types_mastery[op.id] = nil
        set_mastery(player, op.id, 1)
    elseif name == 'learn_talent' then
        learn_talent(player, op.id, op.level, warnings, index)
    elseif name == 'unlearn_talent' then
        unlearn_talent(player, op.id, op.level, warnings, index)
    elseif name == 'set_talent' then
        player.talents[op.id] = math.max(0, tonumber(op.raw) or 0)
    elseif name == 'set_mastery' then
        set_mastery(player, op.id, tonumber(op.mastery) or 1)
    elseif name == 'toggle' then
        -- Applied after ops so a later toggle wins.
    elseif name == 'set_override' or name == 'clear_override'
        or name == 'set_pool_mode' then
        -- Applied after ops.
    elseif name == 'permanent_action' then
        add_warning(warnings, 'unsupported_op',
            ('permanent_action %s is not implemented by the T0.3 spike'):format(tostring(op.action)),
            { opIndex = index })
    else
        add_warning(warnings, 'unsupported_op',
            ('unsupported op %s'):format(tostring(name)),
            { opIndex = index })
    end
end

local function choose_adept(player, toggles, warnings)
    local adept = toggles and toggles.adept or false
    local known = (player.talents.T_ADEPT or 0) > 0
    if adept and not known then
        learn_talent(player, 'T_ADEPT', 1, warnings)
    elseif not adept and known then
        unlearn_talent(player, 'T_ADEPT', nil, warnings)
    end
    if adept then
        if not is_number(player.all_talents_bonus_level)
            or player.all_talents_bonus_level < 1.5 then
            player.all_talents_bonus_level = 1.5
            add_warning(warnings, 'adept_on_learn_missing',
                'T_ADEPT did not set all_talents_bonus_level; forced 1.5',
                { talentId = 'T_ADEPT' })
        end
    else
        player.all_talents_bonus_level = nil
    end
end

local function damage_table(player, method, fallback, warnings)
    local out = {}
    local fn = player and player[method]
    for _, kind in ipairs(DAMAGE_TYPES) do
        local value = fallback
        if type(fn) == 'function' then
            local ok, result = pcall(fn, player, kind)
            if ok and is_number(result) then value = result end
        end
        out[kind] = value
    end
    return out
end

local function derived_context(player)
    local derived = {
        spellpower = call_number(player, 'combatSpellpower'),
        mindpower = call_number(player, 'combatMindpower'),
        physicalpower = call_number(player, 'combatPhysicalpower'),
        steampower = call_number(player, 'combatSteampower'),
        attack = call_number(player, 'combatAttack'),
        attack_ranged = call_number(player, 'combatAttackRanged'),
        spell_crit = call_number(player, 'combatSpellCrit'),
        mind_crit = call_number(player, 'combatMindCrit'),
        physical_crit = call_number(player, 'combatCrit'),
        physical_save = call_number(player, 'combatPhysicalResist'),
        spell_save = call_number(player, 'combatSpellResist'),
        mental_save = call_number(player, 'combatMentalResist'),
        armor = call_number(player, 'combatArmor'),
        armor_hardiness = call_number(player, 'combatArmorHardiness'),
        defense = call_number(player, 'combatDefense'),
        ranged_defense = call_number(player, 'combatDefenseRanged'),
        fatigue = call_number(player, 'combatFatigue'),
        resists = damage_table(player, 'combatGetResist', 0),
        resist_pen = damage_table(player, 'combatGetResistPen', 0),
        damage_increase = damage_table(player, 'combatGetDamageIncrease', 0),
        damage_affinity = damage_table(player, 'combatGetAffinity', 0),
    }
    return derived
end

local PLAYER_SCALARS = {
    'level', 'life', 'max_life', 'life_regen',
    'global_speed', 'movement_speed',
    'combat_physspeed', 'combat_spellspeed', 'combat_mindspeed',
    'combat_physcrit', 'combat_spellcrit', 'combat_mindcrit',
    'combat_atk', 'combat_atk_ranged', 'combat_apr',
    'combat_dam', 'combat_damrange',
    'combat_def', 'combat_def_ranged',
    'combat_armor', 'combat_armor_hardiness',
    'combat_physresist', 'combat_spellresist', 'combat_mentalresist',
    'combat_spellpower', 'combat_mindpower',
    'combat_generic_power', 'combat_generic_crit',
    'combat_spell_friendlyfire', 'combat_crit_reduction',
    'fatigue', 'min_fatigue',
    'healing_factor', 'healing_factor_max',
    'size_category', 'rank',
    'sight', 'lite', 'infravision',
    'stealth', 'see_stealth', 'invisible', 'see_invisible', 'esp_range',
    'spell_cooldown_reduction',
    'mana', 'max_mana', 'stamina', 'max_stamina',
    'equilibrium', 'max_equilibrium',
    'vim', 'max_vim', 'positive', 'max_positive',
    'negative', 'max_negative', 'hate', 'max_hate',
    'paradox', 'max_paradox', 'psi', 'max_psi',
    'feedback', 'max_feedback', 'insanity', 'max_insanity',
    'steam', 'max_steam', 'soul', 'max_soul',
}

local function player_context(player)
    local out = {}
    for _, field in ipairs(PLAYER_SCALARS) do
        local value = number_or_nil(player[field])
        if value ~= nil then out[field] = value end
    end

    out.stats = named_stats(player.stats)
    out.inc_stats = named_stats(player.inc_stats)

    local descriptor = {}
    for _, field in ipairs({ 'subclass', 'subrace', 'class_evolution', 'world',
        'difficulty', 'permadeath', 'sex' }) do
        if player.descriptor and player.descriptor[field] ~= nil then
            descriptor[field] = player.descriptor[field]
        end
    end
    out.descriptor = descriptor

    out.resists = damage_table(player, 'combatGetResist', 0)
    out.resists_pen = damage_table(player, 'combatGetResistPen', 0)
    out.inc_damage = damage_table(player, 'combatGetDamageIncrease', 0)
    out.damage_affinity = damage_table(player, 'combatGetAffinity', 0)

    out.resists_cap = {}
    out.flat_damage_armor = {}
    for _, kind in ipairs(DAMAGE_TYPES) do
        out.resists_cap[kind] = 70
        out.flat_damage_armor[kind] = 0
    end
    return out
end

local function category_context(player)
    local out = {}
    for _, category in ipairs(sorted_keys(player.talents_types or {})) do
        if player.talents_types[category] then
            out[category] = {
                known = true,
                mastery = get_mastery(player, category),
            }
        end
    end
    return out
end

local function known_talents(player)
    local out = {}
    for _, id in ipairs(sorted_keys(player.talents or {})) do
        local raw = player.talents[id]
        if is_number(raw) and raw > 0 then out[id] = raw end
    end
    return out
end

local function effective_levels(player, overrides)
    local out = {}
    for _, id in ipairs(sorted_keys(player.talents or {})) do
        if (player.talents[id] or 0) > 0 then
            if type(player.getTalentLevel) == 'function' then
                local ok, value = pcall(player.getTalentLevel, player, id)
                if ok and is_number(value) then out[id] = value end
            end
            if out[id] == nil then out[id] = player.talents[id] end
        end
    end
    for _, id in ipairs(sorted_keys(overrides or {})) do
        if out[id] ~= nil then out[id] = overrides[id] end
    end
    return out
end

local function known_prodigies(player)
    local out = {}
    for _, id in ipairs(sorted_keys(player.talents or {})) do
        if (player.talents[id] or 0) > 0 then
            local def = player.talents_def and player.talents_def[id]
            local category = talent_category(def)
            -- Prodigies live under uber/* (e.g. T_ADEPT is uber/cunning), not
            -- a single prodigies/* tree.
            if type(category) == 'string' and category:match('^uber/') then
                out[#out + 1] = id
            end
        end
    end
    return out
end

local function permanent_items(character)
    local out = {}
    for _, id in ipairs((character.base and character.base.permanent_items) or {}) do
        out[#out + 1] = { id = id, name = id, carrierStats = {} }
    end
    return out
end

local function pools_context(player, character)
    local totals = pool_totals(player.level)
    local pools = {
        stats = player.unused_stats or 0,
        class = player.unused_talents or 0,
        generic = player.unused_generics or 0,
        category = player.unused_talents_types or 0,
        prodigy = player.unused_prodigies or 0,
        manualApplied = character.pools and character.pools.mode == 'manual' or false,
        sources = {
            stats = totals.stats,
            class = totals.class,
            generic = totals.generic,
            category = totals.category,
            prodigy = totals.prodigy,
        },
    }
    if pools.manualApplied then
        local manual = character.pools and character.pools.manual or {}
        for key, value in pairs(manual) do
            if pools[key] ~= nil and is_number(value) then pools[key] = value end
        end
    end
    return pools
end

local function build_snapshot(character)
    local warnings = {}
    local player = new_player()
    initialise_base(player, character)

    game.player = player

    local ops = character.ops or {}
    for index, op in ipairs(ops) do
        if type(op) == 'table' and type(op.op) == 'string' then
            local ok, err = pcall(apply_op, player, op, index, warnings)
            if not ok then
                add_warning(warnings, 'op_failed', tostring(err), { opIndex = index })
            end
        else
            add_warning(warnings, 'bad_op', 'op must be an object with an op name',
                { opIndex = index })
        end
    end

    local toggles = character.toggles or {}
    choose_adept(player, toggles, warnings)

    local overrides = character.overrides or {}
    local context = {
        player = player_context(player),
        derived = derived_context(player),
    }
    for _, id in ipairs(sorted_keys(overrides.derived or {})) do
        context.derived[id] = overrides.derived[id]
    end

    local engine = engine_identity()
    local canonical = json.encode(context, { sort_keys = true })
    local context_key = ('%s:%s:%s'):format(engine.version, engine.dlcHash,
        hash_string(canonical))

    local known = {
        talents = known_talents(player),
        categories = category_context(player),
    }
    for _, category in ipairs(sorted_keys(overrides.mastery or {})) do
        if known.categories[category] then
            known.categories[category].mastery = overrides.mastery[category]
        end
    end

    return {
        schema = SCHEMA,
        engine = engine,
        contextKey = context_key,
        context = context,
        known = known,
        effectiveLevels = effective_levels(player, overrides.effective_levels),
        pools = pools_context(player, character),
        prodigies = {
            known = known_prodigies(player),
            ringGranted = json.null,
            points = player.unused_prodigies or 0,
            slots = {
                level25 = player.level >= 25,
                level42 = player.level >= 42,
                christmas = toggles.christmas and true or false,
                ring = toggles.writhing_ring and true or false,
            },
        },
        items = {
            permanent = permanent_items(character),
        },
        warnings = warnings,
    }
end

-- Find a deterministic talent with an on_learn callback.  `categories` limits
-- the search to categories the replay knows.
function M.find_on_learn_talent(categories)
    local allowed = nil
    if categories then
        allowed = {}
        for _, category in ipairs(categories) do allowed[category] = true end
    end
    local defs = Actor.talents_def or {}
    local ids = {}
    for id, def in pairs(defs) do
        if type(def) == 'table' and type(def.on_learn) == 'function' then
            local category = talent_category(def)
            if not allowed or allowed[category] then ids[#ids + 1] = id end
        end
    end
    table.sort(ids)
    return ids[1]
end

-- Worker entry point.  Returns a bare Snapshot; worker.lua wraps it in
-- {ok=true,result=...}.  A table with `ok` is returned as-is on failure.
function M.handle(req)
    req = req or {}
    local character = req.character
    if character == nil and req.schema == SCHEMA then character = req end
    if type(character) ~= 'table' then
        return { ok = false, code = 'bad_request', error = 'missing character document' }
    end

    local saved_player = game.player
    local saved_spoilers = spoilers and spoilers.character
    local ok, result = pcall(build_snapshot, character)
    game.player = saved_player
    if spoilers then spoilers.character = saved_spoilers end

    if not ok then
        return { ok = false, code = 'snapshot_error', error = tostring(result) }
    end
    return result
end

M.builder_snapshot = M.handle
M._build_snapshot = build_snapshot

return M
