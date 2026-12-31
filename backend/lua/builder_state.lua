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

-- A builder replay pays points the way LevelupDialog does: level-ups grant the
-- totals, learning a talent costs one class/generic/prodigy point per raw
-- level, and learning or improving a category costs one category point.
-- ActorTalents:learnTalent() itself never spends points, so the replay has to
-- keep the ledger beside the fake actor.  Only op-driven spending is refunded;
-- base (birth/vault) talents are free and therefore have nothing to refund.
local function builder_state(player)
    player._builder_spent = player._builder_spent
        or { class = 0, generic = 0, category = 0, prodigy = 0 }
    player._builder_charged = player._builder_charged or {}
    player._builder_category_charged = player._builder_category_charged or {}
    player._builder_mastery_charged = player._builder_mastery_charged or {}
    return player._builder_spent
end

local function add_spent(player, kind, amount)
    if not amount or amount == 0 then return end
    local spent = builder_state(player)
    spent[kind] = (spent[kind] or 0) + amount
end

local function charge_talent(player, id, amount, kind)
    if amount <= 0 then return end
    add_spent(player, kind, amount)
    player._builder_charged[id] = (player._builder_charged[id] or 0) + amount
end

local function refund_talent(player, id, amount, kind)
    if amount <= 0 then return end
    local charged = player._builder_charged[id] or 0
    local refund = math.min(amount, charged)
    if refund <= 0 then return end
    charged = charged - refund
    player._builder_charged[id] = charged > 0 and charged or nil
    add_spent(player, kind, -refund)
end

local function talent_point_kind(def)
    local category = talent_category(def)
    -- Prodigies live under uber/* (e.g. T_ADEPT is uber/cunning).
    if type(category) == 'string' and category:match('^uber/') then
        return 'prodigy'
    end
    if def and def.generic then return 'generic' end
    return 'class'
end

local function add_warning(warnings, code, message, extra)
    local warning = { code = code, message = message }
    if extra then
        for key, value in pairs(extra) do warning[key] = value end
    end
    warnings[#warnings + 1] = warning
end

local function initialise_base(player, character, warnings)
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

    -- The vault sheet exposes the final healing factor, while the engine would
    -- otherwise start every fresh actor at 1. Keep it as a raw actor field so
    -- the snapshot context and talent descriptions use the imported value.
    if is_number(base.healing_factor) then
        player.healing_factor = base.healing_factor
    end

    local con = call_number(player, 'getCon', DEFAULT_STATS.con)
    player.max_life = 100 + player.level * 10 + con * 5
    player.life = player.max_life

    builder_state(player)
    player._builder_pool_bonus = {
        stats = 0, class = 0, generic = 0, category = 0, prodigy = 0,
    }
    player._builder_stat_bonus = 0
    player._builder_permanent_done = {}
    player._builder_permanent_items = {}
    for _, id in ipairs(base.permanent_items or {}) do
        player._builder_permanent_items[id] = true
    end
    player._builder_toggles = copy(character.toggles or {})
    local overrides = character.overrides or {}
    player._builder_overrides = {
        derived = copy(overrides.derived or {}),
        effective_levels = copy(overrides.effective_levels or {}),
        mastery = copy(overrides.mastery or {}),
        player = copy(overrides.player or {}),
    }
    local pools = character.pools or {}
    player._builder_pools = {
        mode = pools.mode == 'manual' and 'manual' or 'computed',
        manual = copy(pools.manual or {}),
    }

    for _, id in ipairs(sorted_keys(base.talents or {})) do
        if player.talents_def and player.talents_def[id] then
            player.talents[id] = base.talents[id]
        else
            add_warning(warnings, 'talent_unknown',
                ('unknown talent %s in base'):format(tostring(id)),
                { talentId = id })
        end
    end

    for _, category in ipairs(sorted_keys(base.talents_types or {})) do
        local entry = base.talents_types[category] or {}
        if entry.known ~= false then
            if not (player.talents_types_def and player.talents_types_def[category]) then
                add_warning(warnings, 'category_unknown',
                    ('unknown talent category %s in base'):format(tostring(category)),
                    { categoryId = category })
            else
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
    end

    local totals = pool_totals(player.level)
    player.unused_stats = totals.stats
    player.unused_talents = totals.class
    player.unused_generics = totals.generic
    player.unused_talents_types = totals.category
    player.unused_prodigies = totals.prodigy
end

local function learn_category(player, id, warnings, op_index, free)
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
    if not free then
        add_spent(player, 'category', 1)
        player._builder_category_charged[id] = true
    end
    return true
end

local function learn_talent(player, id, level, warnings, op_index, free)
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
    local added = (player.talents[id] or 0) - before
    if added > 0 and not free then
        charge_talent(player, id, math.min(requested, added), talent_point_kind(def))
    end
    return true
end

local function unlearn_talent(player, id, level, warnings, op_index)
    local def = player.talents_def and player.talents_def[id]
    local current = player.talents[id] or 0
    if current <= 0 then
        if not def then
            add_warning(warnings, 'talent_unknown',
                ('unknown talent %s'):format(tostring(id)),
                { opIndex = op_index, talentId = id })
        end
        return false
    end
    local amount = level and math.max(1, math.floor(level)) or current
    local after = current
    if type(player.unlearnTalent) == 'function' then
        local ok = pcall(player.unlearnTalent, player, id, amount)
        if ok then
            after = player.talents[id] or 0
        end
    end
    if after == current then
        player.talents[id] = math.max(0, current - amount)
        after = player.talents[id]
        if after == 0 and def and type(def.on_unlearn) == 'function' then
            pcall(def.on_unlearn, player, def)
        end
    end
    if def then
        refund_talent(player, id, current - after, talent_point_kind(def))
    end
    return true
end

local function get_mastery(player, category)
    if type(player.getTalentTypeMastery) == 'function' then
        local ok, value = pcall(player.getTalentTypeMastery, player, category)
        if ok and is_number(value) then return value end
    end
    return 1 + (player.talents_types_mastery and player.talents_types_mastery[category] or 0)
end

local function set_mastery(player, id, mastery, warnings, op_index)
    local def = player.talents_types_def and player.talents_types_def[id]
    if not def then
        if warnings then
            add_warning(warnings, 'category_unknown',
                ('unknown talent category %s'):format(tostring(id)),
                { opIndex = op_index, categoryId = id })
        end
        return
    end

    local before = get_mastery(player, id)
    local raised = mastery > before + 1e-9
    local lowered = mastery <= 1 + 1e-9
    if raised and not player._builder_mastery_charged[id] then
        add_spent(player, 'category', 1)
        player._builder_mastery_charged[id] = true
    elseif lowered and player._builder_mastery_charged[id] then
        player._builder_mastery_charged[id] = nil
        add_spent(player, 'category', -1)
    end

    if type(player.setTalentTypeMastery) == 'function' then
        pcall(player.setTalentTypeMastery, player, id, mastery)
    else
        player.talents_types_mastery[id] = mastery - 1
    end
end

local function refund_category_points(player, id)
    if player._builder_category_charged[id] then
        player._builder_category_charged[id] = nil
        add_spent(player, 'category', -1)
    end
    if player._builder_mastery_charged[id] then
        player._builder_mastery_charged[id] = nil
        add_spent(player, 'category', -1)
    end
end

local ORB_ITEMS = {
    orb_undeath = 'ORB_UNDEATH',
    orb_dragon = 'ORB_DRAGON',
    orb_elements = 'ORB_ELEMENTS',
    orb_destruction = 'ORB_DESTRUCTION',
}

local ORB_CARRIER_STATS = {
    orb_undeath = { dex = 6 },
    orb_dragon = { cun = 6 },
    orb_elements = { mag = 6 },
    orb_destruction = { str = 6 },
}

local function add_pool_bonus(player, kind, amount)
    local bonus = player._builder_pool_bonus
    if not bonus then return end
    bonus[kind] = (bonus[kind] or 0) + (amount or 0)
end

local function add_inc_stat(player, stat, amount)
    local id = stat_id(stat)
    player.inc_stats = player.inc_stats or {}
    player.inc_stats[id] = (player.inc_stats[id] or 0) + (amount or 0)
    if id ~= stat then player.inc_stats[stat] = nil end
end

local function grant_category_mastery(player, id, bonus, warnings, index)
    if not (player.talents_types and player.talents_types[id]) then
        return learn_category(player, id, warnings, index, true)
    end
    local mastery = get_mastery(player, id) + (bonus or 0)
    if type(player.setTalentTypeMastery) == 'function' then
        pcall(player.setTalentTypeMastery, player, id, mastery)
    else
        player.talents_types_mastery = player.talents_types_mastery or {}
        player.talents_types_mastery[id] = mastery - 1
    end
    return true
end

local function grant_talent_once(player, id, warnings, index)
    if (player.talents and player.talents[id] or 0) <= 0 then
        learn_talent(player, id, 1, warnings, index, true)
    end
end

local function apply_permanent_action(player, action, warnings, index)
    local done = player._builder_permanent_done or {}
    player._builder_permanent_done = done
    if done[action] then return end
    done[action] = true

    local item = ORB_ITEMS[action]
    if item then
        player._builder_permanent_items[item] = true
        local stats = ORB_CARRIER_STATS[action] or {}
        for stat, value in pairs(stats) do add_inc_stat(player, stat, value) end
        return
    end

    if action == 'heart' or action == 'corrupted_heart' then
        add_pool_bonus(player, 'stats', 3)
        add_pool_bonus(player, 'class', 1)
        add_pool_bonus(player, 'generic', 1)
        player._builder_toggles.heart = action == 'heart' and 'nature' or 'corrupted'
        if action == 'heart' then
            grant_category_mastery(player, 'wild-gift/harmony', 0.2, warnings, index)
        else
            grant_category_mastery(player, 'corruption/vile-life', 0.2, warnings, index)
        end
        return
    end

    if action == 'corrupt_heart' then
        player._builder_toggles.heart = 'corrupted'
        return
    end

    if action == 'wyrm_bile' then
        add_pool_bonus(player, 'category', 1)
        local roll = player._builder_wyrm_roll
        if type(roll) == 'table' then
            for stat_index, stat in ipairs({ 'str', 'dex', 'mag', 'wil', 'cun', 'con' }) do
                local delta = math.floor(tonumber(roll[stat_index]) or 0)
                if delta ~= 0 then
                    local id = stat_id(stat)
                    local before = tonumber(player.stats[id]) or DEFAULT_STATS[stat]
                    local after = math.max(1, math.min(100, before + delta))
                    player.stats[id] = after
                    if id ~= stat then player.stats[stat] = nil end
                    if after > before then
                        player._builder_stat_bonus =
                            (player._builder_stat_bonus or 0) + (after - before)
                    end
                end
            end
        else
            add_warning(warnings, 'missing_roll',
                'wyrm_bile needs a stored stat roll for deterministic replay',
                { opIndex = index })
        end
        return
    end

    if action == 'elixir_focus' then
        add_pool_bonus(player, 'class', 2)
        player._builder_toggles.elixir_focus = true
        return
    end
    if action == 'elixir_foundations' then
        add_pool_bonus(player, 'generic', 2)
        player._builder_toggles.elixir_foundations = true
        return
    end
    if action == 'elixir_brawn' then
        add_inc_stat(player, 'str', 3)
        add_inc_stat(player, 'con', 3)
        player._builder_toggles.elixir_brawn = true
        return
    end
    if action == 'elixir_stoneskin' then
        player.combat_armor = (tonumber(player.combat_armor) or 0) + 4
        player._builder_toggles.elixir_stoneskin = true
        return
    end
    if action == 'elixir_fox' then
        add_inc_stat(player, 'dex', 3)
        add_inc_stat(player, 'cun', 3)
        player._builder_toggles.elixir_fox = true
        return
    end
    if action == 'elixir_avoidance' then
        player.combat_def = (tonumber(player.combat_def) or 0) + 6
        player._builder_toggles.elixir_avoidance = true
        return
    end
    if action == 'elixir_precision' then
        player.combat_physcrit = (tonumber(player.combat_physcrit) or 0) + 4
        player._builder_toggles.elixir_precision = true
        return
    end
    if action == 'elixir_mysticism' then
        add_inc_stat(player, 'mag', 3)
        add_inc_stat(player, 'wil', 3)
        player._builder_toggles.elixir_mysticism = true
        return
    end
    if action == 'elixir_savior' then
        player.combat_physresist = (tonumber(player.combat_physresist) or 0) + 4
        player.combat_spellresist = (tonumber(player.combat_spellresist) or 0) + 4
        player.combat_mentalresist = (tonumber(player.combat_mentalresist) or 0) + 4
        player._builder_toggles.elixir_savior = true
        return
    end
    if action == 'elixir_mastery' then
        add_pool_bonus(player, 'stats', 4)
        player._builder_toggles.elixir_mastery = true
        return
    end
    if action == 'elixir_explosive_force' then
        player.combat_spellcrit = (tonumber(player.combat_spellcrit) or 0) + 4
        player._builder_toggles.elixir_explosive_force = true
        return
    end
    if action == 'elixir_serendipity' then
        add_inc_stat(player, 'lck', 5)
        player._builder_toggles.elixir_serendipity = true
        return
    end
    if action == 'antimagic' or action == 'antimagic_adept' then
        player.forbid_arcane = true
        player._builder_toggles.antimagic = true
        grant_category_mastery(player, 'wild-gift/antimagic', 0.1, warnings, index)
        grant_talent_once(player, 'T_RESOLVE', warnings, index)
        if action == 'antimagic_adept' then
            player._builder_toggles.antimagic_adept = true
            grant_category_mastery(player, 'wild-gift/fungus', 0.1, warnings, index)
            grant_talent_once(player, 'T_ANTIMAGIC_ADEPT', warnings, index)
        end
        return
    end

    add_warning(warnings, 'unsupported_op',
        ('permanent_action %s does not change the snapshot context'):format(tostring(action)),
        { opIndex = index })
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
        learn_category(player, op.id, warnings, index, op.free)
    elseif name == 'unlearn_category' then
        local def = player.talents_types_def and player.talents_types_def[op.id]
        if not def then
            add_warning(warnings, 'category_unknown',
                ('unknown talent category %s'):format(tostring(op.id)),
                { opIndex = index, categoryId = op.id })
        elseif player.talents_types[op.id] then
            player.talents_types[op.id] = nil
            player.talents_types_mastery[op.id] = nil
            refund_category_points(player, op.id)
        end
    elseif name == 'reset_category' then
        local def = player.talents_types_def and player.talents_types_def[op.id]
        if not def then
            add_warning(warnings, 'category_unknown',
                ('unknown talent category %s'):format(tostring(op.id)),
                { opIndex = index, categoryId = op.id })
        end
        for _, id in ipairs(sorted_keys(player.talents or {})) do
            local talent_def = player.talents_def and player.talents_def[id]
            if talent_category(talent_def) == op.id then
                unlearn_talent(player, id, nil, warnings, index)
            end
        end
        refund_category_points(player, op.id)
        player.talents_types[op.id] = nil
        player.talents_types_mastery[op.id] = nil
        if type(player.setTalentTypeMastery) == 'function' then
            pcall(player.setTalentTypeMastery, player, op.id, 1)
        else
            player.talents_types_mastery[op.id] = 0
        end
    elseif name == 'learn_talent' then
        learn_talent(player, op.id, op.level, warnings, index, op.free)
    elseif name == 'unlearn_talent' then
        unlearn_talent(player, op.id, op.level, warnings, index)
    elseif name == 'set_talent' then
        local def = player.talents_def and player.talents_def[op.id]
        local raw = math.max(0, tonumber(op.raw) or 0)
        local before = player.talents[op.id] or 0
        player.talents[op.id] = raw
        if not def then
            add_warning(warnings, 'talent_unknown',
                ('unknown talent %s'):format(tostring(op.id)),
                { opIndex = index, talentId = op.id })
        elseif raw > before then
            charge_talent(player, op.id, raw - before, talent_point_kind(def))
        elseif raw < before then
            refund_talent(player, op.id, before - raw, talent_point_kind(def))
        end
    elseif name == 'set_mastery' then
        set_mastery(player, op.id, tonumber(op.mastery) or 1, warnings, index)
    elseif name == 'toggle' then
        if player._builder_toggles and op.name then
            player._builder_toggles[op.name] = op.value and true or false
        end
    elseif name == 'set_override' then
        local target = player._builder_overrides and player._builder_overrides[op.target]
        if target and op.id then
            local value = tonumber(op.value)
            if value then target[op.id] = value end
        end
    elseif name == 'clear_override' then
        local target = player._builder_overrides and player._builder_overrides[op.target]
        if target and op.id then target[op.id] = nil end
    elseif name == 'set_pool_mode' then
        if player._builder_pools then
            player._builder_pools.mode = op.mode == 'manual' and 'manual' or 'computed'
            if op.values ~= nil then
                player._builder_pools.manual = copy(op.values)
            end
        end
    elseif name == 'permanent_action' then
        player._builder_wyrm_roll = op.roll
        apply_permanent_action(player, op.action, warnings, index)
        player._builder_wyrm_roll = nil
    else
        add_warning(warnings, 'unsupported_op',
            ('unsupported op %s'):format(tostring(name)),
            { opIndex = index })
    end
end

local function choose_adept(player, warnings)
    local toggles = player._builder_toggles or {}
    local adept = toggles.adept or false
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
    'mana_regen', 'stamina_regen', 'psi_regen', 'equilibrium_regen',
    'vim_regen', 'positive_regen', 'negative_regen', 'hate_regen',
    'paradox_regen', 'soul_regen', 'steam_regen', 'insanity_regen',
    'air_regen',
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

local PLAYER_SCALAR_DEFAULTS = {
    healing_factor_max = 2.5,
    infravision = 0,
    stealth = 0,
    see_stealth = 0,
    invisible = 0,
    see_invisible = 0,
}

local function player_context(player)
    local out = {}
    for _, field in ipairs(PLAYER_SCALARS) do
        local value = number_or_nil(player[field])
        if value ~= nil then out[field] = value end
    end
    for field, default in pairs(PLAYER_SCALAR_DEFAULTS) do
        if out[field] == nil then out[field] = default end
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

local function permanent_items(player)
    local out = {}
    local ids = player._builder_permanent_items or {}
    for _, id in ipairs(sorted_keys(ids)) do
        out[#out + 1] = { id = id, name = id, carrierStats = {} }
    end
    return out
end

local function stats_spent(player, character)
    local base = (character.base and character.base.stats) or {}
    local spent = -(player._builder_stat_bonus or 0)
    for _, stat in ipairs(STATS) do
        local base_value = stat_value(base, stat)
        if base_value == nil then base_value = DEFAULT_STATS[stat] end
        local current = stat_value(player.stats, stat)
        if is_number(current) and is_number(base_value) and current > base_value then
            spent = spent + (current - base_value)
        end
    end
    return spent
end

local function pools_context(player, character)
    local totals = pool_totals(player.level)
    local bonus = player._builder_pool_bonus or {}
    local sources = {
        stats = totals.stats + (bonus.stats or 0),
        class = totals.class + (bonus.class or 0),
        generic = totals.generic + (bonus.generic or 0),
        category = totals.category + (bonus.category or 0),
        prodigy = totals.prodigy + (bonus.prodigy or 0),
    }
    local spent = builder_state(player)
    local pools = {
        stats = sources.stats - stats_spent(player, character),
        class = sources.class - (spent.class or 0),
        generic = sources.generic - (spent.generic or 0),
        category = sources.category - (spent.category or 0),
        prodigy = sources.prodigy - (spent.prodigy or 0),
        manualApplied = player._builder_pools
            and player._builder_pools.mode == 'manual' or false,
        sources = sources,
    }
    if pools.manualApplied then
        local manual = player._builder_pools.manual or {}
        for key, value in pairs(manual) do
            if pools[key] ~= nil and is_number(value) then pools[key] = value end
        end
    end
    return pools
end

local function build_snapshot(character)
    local warnings = {}
    local player = new_player()
    initialise_base(player, character, warnings)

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

    choose_adept(player, warnings)

    local toggles = player._builder_toggles or {}
    local overrides = player._builder_overrides or {
        derived = {}, effective_levels = {}, mastery = {}, player = {},
    }
    for _, id in ipairs(sorted_keys(overrides.player or {})) do
        local value = tonumber(overrides.player[id])
        if value then player[id] = value end
    end
    local pools = pools_context(player, character)

    local context = {
        player = player_context(player),
        derived = derived_context(player),
    }
    for _, id in ipairs(sorted_keys(overrides.derived or {})) do
        local value = tonumber(overrides.derived[id])
        if value then context.derived[id] = value end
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
            local value = tonumber(overrides.mastery[category])
            if value then known.categories[category].mastery = value end
        end
    end

    return {
        schema = SCHEMA,
        engine = engine,
        contextKey = context_key,
        context = context,
        known = known,
        effectiveLevels = effective_levels(player, overrides.effective_levels),
        pools = pools,
        prodigies = {
            known = known_prodigies(player),
            ringGranted = json.null,
            points = pools.prodigy,
            slots = {
                level25 = player.level >= 25,
                level42 = player.level >= 42,
                christmas = toggles.christmas and true or false,
                ring = toggles.writhing_ring and true or false,
            },
        },
        items = {
            permanent = permanent_items(player),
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
    if character.schema ~= nil and character.schema ~= SCHEMA then
        return { ok = false, code = 'bad_request', error = 'unsupported character schema' }
    end

    -- The snapshot is built on a throw-away actor.  `game.player` is the only
    -- piece of global renderer state replay touches, so restore it (and the
    -- spoiler scope) on every exit path, including Lua errors.  This is what
    -- keeps a following /talents/T_FLAME render working.
    local saved_player = game.player
    local saved_spoilers = spoilers and spoilers.character
    local ok, result = pcall(build_snapshot, character)
    game.player = saved_player
    if spoilers then spoilers.character = saved_spoilers end

    if not ok then
        return { ok = false, code = 'snapshot_error', error = tostring(result) }
    end
    if type(result) ~= 'table' then
        return { ok = false, code = 'snapshot_error', error = 'snapshot returned no result' }
    end
    return result
end

M.builder_snapshot = M.handle
M._build_snapshot = build_snapshot

return M
