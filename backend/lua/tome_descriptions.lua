-- Talent description generator for the live REST service.
--
-- Derived from tometips/talent_spoilers.lua.  The original script renders every
-- talent at every mastery and writes JSON files; this module keeps the engine
-- loaded and renders one talent/mastery on demand.

require 'tip.engine'

local Actor = require 'mod.class.Actor'
local ActorTalents = require 'engine.interface.ActorTalents'

-- Some newer rendering paths pass arguments in the wrong order for their
-- format specifiers.  Keep normal renders on the engine path; only a failed
-- string.tformat retries by matching numeric/string arguments to conversion
-- slots, and reports the recovery once per format string.
local base_tformat = string.tformat
local tformat_warned = {}

local function tformat_slots(fmt)
    if type(fmt) ~= 'string' or fmt:find('%%%d+%$') then return nil end
    local slots, index = {}, 1
    while index <= #fmt do
        if fmt:sub(index, index) ~= '%' then
            index = index + 1
        elseif fmt:sub(index + 1, index + 1) == '%' then
            index = index + 2
        else
            local scan = index + 1
            while scan <= #fmt and not fmt:sub(scan, scan):match('[diouxXeEfgGcqs]') do
                if fmt:sub(scan, scan):match('%d') and fmt:sub(scan + 1, scan + 1) == '$' then
                    return nil
                end
                scan = scan + 1
            end
            if scan > #fmt then return nil end
            local conv = fmt:sub(scan, scan)
            slots[#slots + 1] = (conv == 's' or conv == 'q') and 's' or 'n'
            index = scan + 1
        end
    end
    return slots
end

local function recover_tformat(fmt, args, count)
    local slots = tformat_slots(fmt)
    if not slots then return nil end
    local numbers, strings = {}, {}
    for i = 1, count do
        local value = args[i]
        if type(value) == 'number' then
            numbers[#numbers + 1] = value
        elseif type(value) == 'string' then
            strings[#strings + 1] = value
        end
    end
    local ordered, ni, si = {}, 0, 0
    for _, slot in ipairs(slots) do
        if slot == 'n' then
            ni = ni + 1
            if numbers[ni] == nil then return nil end
            ordered[#ordered + 1] = numbers[ni]
        else
            si = si + 1
            if strings[si] == nil then return nil end
            ordered[#ordered + 1] = strings[si]
        end
    end
    local ok, output = pcall(string.format, fmt, unpack(ordered))
    if ok then return output end
    return nil
end

if base_tformat then
    string.tformat = function(fmt, ...)
        local args_count = select('#', ...)
        local ok, result = pcall(base_tformat, fmt, ...)
        if ok then return result end
        local args = {...}
        local recovered = recover_tformat(fmt, args, args_count)
        if recovered ~= nil then
            if type(fmt) == 'string' and not tformat_warned[fmt] then
                tformat_warned[fmt] = true
                local preview = fmt:gsub('%s+', ' '):sub(1, 120)
                io.stderr:write(('Warning: recovered malformed tformat arguments: %s\n'):format(preview))
            end
            return recovered
        end
        error(result, 0)
    end
end

masteries = { 0.8, 1.0, 1.1, 1.2, 1.3, 1.5 }

spoilers = {
    active = {
        mastery = 1.3,
        stat_power = 100,
        paradox = 300,
        _level = 50,
        _life = 1000,
        _max_life = 1000,
        _archery_range = 10,
        _shield_block = 200,
        psi = 50,
        max_psi = 100,
        steam = 100,
    },

    all_active = {
        { stat_power=10,  _level=1,  talent_level=1},
        { stat_power=25,  _level=10, talent_level=1},
        { stat_power=50,  _level=25, talent_level=1},
        { stat_power=75,  _level=40, talent_level=1},
        { stat_power=100, _level=50, talent_level=1},
        { stat_power=100, _level=50, talent_level=2},
        { stat_power=100, _level=50, talent_level=3},
        { stat_power=100, _level=50, talent_level=4},
        { stat_power=100, _level=50, talent_level=5},
    },

    default_active = {
        stat = 100,
        power = 100,
        _level = 50,
        talent_level = 0,
    },

    used = {
    },

    character = nil,

    usedParadoxOnly = function(self)
        return #table.keys(self.used) == 1 and self.used.paradox
    end,

    usedMessage = function(self, disable, prev_results)
        disable = disable or {}
        local msg = {}

        local use_talent = self.used.talent and not disable.talent
        if use_talent then
            if self.active.alt_talent then
                msg[#msg+1] = Actor.talents_def[self.active.alt_talent_fake_id or self.active.talent_id].name .. " talent levels 1-5"
            else
                msg[#msg+1] = "talent levels 1-5"
            end

            if self.used.mastery then msg[#msg+1] = ("talent mastery %.2f"):format(self.active.mastery) end
        end

        local stat_power_text
        local level_text
        -- As in determineDisabled, if both stats / powers and talents have an
        -- effect, hide the stats / powers to cut down on space usage.
        if use_talent then
            stat_power_text = tostring(self.active.stat_power)
            level_text = tostring(self.active._level)
        else
            stat_power_text = '10, 25, 50, 75, 100' -- HACK: Duplicated from self.all_active
            level_text = '1, 10, 25, 40, 50'
        end

        local use_stat_power = false
        if not disable.stat_power then
            for k, v in pairs(self.used.stat or {}) do
                if v then msg[#msg+1] = ("%s %s"):format(Actor.stats_def[k].name, stat_power_text) use_stat_power = true end
            end
            if self.used.attack then msg[#msg+1] = ("accuracy %s"):format(stat_power_text) use_stat_power = true end
            if self.used.physicalpower then msg[#msg+1] = ("physical power %s"):format(stat_power_text) use_stat_power = true end
            if self.used.spellpower then msg[#msg+1] = ("spellpower %s"):format(stat_power_text) use_stat_power = true end
            if self.used.mindpower then msg[#msg+1] = ("mindpower %s"):format(stat_power_text) use_stat_power = true end
            if self.used.steampower then msg[#msg+1] = ("steampower %s"):format(stat_power_text) use_stat_power = true end
            if self.used.combat_physresist then msg[#msg+1] = ("physical save %s"):format(stat_power_text) use_stat_power = true end
            if self.used.combat_spellresist then msg[#msg+1] = ("spell save %s"):format(stat_power_text) use_stat_power = true end
            if self.used.combat_mentalresist then msg[#msg+1] = ("mental save %s"):format(stat_power_text) use_stat_power = true end
        end

        if self.used.level and not disable.stat_power then
            msg[#msg+1] = 'character level ' .. level_text
            use_stat_power = true   -- not exactly, but close enough
        end

        if self.used.paradox then msg[#msg+1] = ("paradox %i"):format(self.active.paradox) use_stat_power = true end

        if self.used.psi and self.used.max_psi then
            -- MAJOR HACK: If it looks like we're in a "(max %d)" block, then
            -- don't include the psi percentage.  Also hard-code the fact that
            -- radius doesn't depend on psi percentage.
            if prev_results[#prev_results-1] ~= 'radius' and not (prev_results[#prev_results-2] == '(' and prev_results[#prev_results-1] == 'max') then
                msg[#msg+1] = ("psi %i%%"):format(self.active.psi / self.active.max_psi * 100)
            end
        elseif self.used.psi or self.used.max_psi then
            error("Unexpected use of psi without max_psi or vice versa")
        end

        if self.used._shield_block then
            msg[#msg+1] = ("shield block %i"):format(self.active._shield_block)
        end

        local css_class
        if use_stat_power and use_talent then
            css_class = 'variable'
        elseif use_stat_power then
            css_class = 'stat-variable'
        else
            css_class = 'talent-variable'
        end

        return (self:usedParadoxOnly() and "Value for&#10;" or "Values for&#10;") .. table.concat(msg, ",&#10;"), css_class
    end,

    determineDisabled = function(self, results)
        assert(#results == 9)

        if table.allSame(results) then
            return results[1], {}
        elseif table.allSame(results, 5, 9) then
            return table.concat(results, ', ', 1, 5), { talent = true }
        elseif table.allSame(results, 1, 5) then
            return table.concat(results, ', ', 5, 9), { stat_power = true }
        else
            return table.concat(results, ', ', 5, 9), {}
        end
    end,

    formatResults = function(self, results, prev_results)
        local new_result, disabled = self:determineDisabled(results)
        local message, css_class = self:usedMessage(disabled, prev_results)
        return '<acronym class="' .. css_class .. '" title="' .. message .. '">' .. new_result .. '</acronym>'
    end,

    pointMessage = function(self)
        local msg = { 'Values for', 'talent levels 1-5' }
        if self.active.mastery then
            msg[#msg+1] = ('talent mastery %.2f'):format(self.active.mastery)
        end
        if self.character then
            local name = tostring(self.character.character_name or ''):match('^%s*(.-)%s*$')
            msg[#msg+1] = (name and name ~= '') and name or 'current character'
        end
        return table.concat(msg, '&#10;')
    end,

    formatPointResults = function(self, results)
        if table.allSame(results) then return results[1] end
        local parts = {}
        local trailing = ''
        for i, v in ipairs(results) do
            local base, suffix = v:match('^(.-)([%.,]+)$')
            if base and base ~= '' then
                v = base
                if i == #results and suffix:find('[%.;:]') then trailing = suffix end
            end
            parts[#parts+1] = ('<span class="talent-point talent-point-%d">%s</span>')
                :format(i, v)
        end
        return '<acronym class="talent-points" title="' .. self:pointMessage() .. '">'
            .. table.concat(parts, ', ') .. trailing .. '</acronym>'
    end,

    blacklist_talent_type = {
        ["chronomancy/temporal-archery"] = true,
        ["psionic/psi-archery"] = true,
        ["sher'tul/fortress"] = true,
        ["tutorial"] = true,
        ["wild-gift/malleable-body"] = true,
        ["spell/war-alchemy"] = true,
    },

    blacklist_talent = {
        ["T_SHERTUL_FORTRESS_GETOUT"] = true,
        ["T_SHERTUL_FORTRESS_BEAM"] = true,
        ["T_SHERTUL_FORTRESS_ORBIT"] = true,
        ["T_GLOBAL_CD"] = true,
    },

    alt_talent_type = {
        ["cunning/poisons-effects"] = Actor.T_VILE_POISONS,
        ["cunning/traps"] = Actor.T_TRAP_MASTERY,
        ["chronomancy/manifold"] = Actor.T_WEAPON_MANIFOLD,
    },

    alt_talent = {
    },

    talent_passthrough = {
    }
}

if Actor.T_WARP_MINE_TOWARD then
    spoilers.alt_talent[Actor.T_WARP_MINE_TOWARD] = Actor.T_WARP_MINES
    spoilers.alt_talent[Actor.T_WARP_MINE_AWAY] = Actor.T_WARP_MINES
end
if Actor.T_VOLCANIC_ROCK then
    spoilers.talent_passthrough[Actor.T_VOLCANIC_ROCK] = { [Actor.T_VOLCANO] = true }
end
if Actor.T_BOULDER_ROCK then
    spoilers.talent_passthrough[Actor.T_BOULDER_ROCK] = { [Actor.T_THROW_BOULDER] = true }
end

local player = game.player
local base = {
    getStat = player.getStat,
    combatAttack = player.combatAttack,
    combatAttackRanged = player.combatAttackRanged,
    combatPhysicalpower = player.combatPhysicalpower,
    combatSpellpower = player.combatSpellpower,
    combatMindpower = player.combatMindpower,
    combatSteampower = player.combatSteampower,
    combatPhysicalResist = player.combatPhysicalResist,
    combatSpellResist = player.combatSpellResist,
    combatMentalResist = player.combatMentalResist,
    combatSpellCrit = player.combatSpellCrit,
    combatMindCrit = player.combatMindCrit,
    combatCrit = player.combatCrit,
    combatDefense = player.combatDefense,
    combatDefenseRanged = player.combatDefenseRanged,
    combatArmor = player.combatArmor,
    combatArmorHardiness = player.combatArmorHardiness,
    combatFatigue = player.combatFatigue,
    combatGetResist = player.combatGetResist,
    combatGetResistPen = player.combatGetResistPen,
    combatGetDamageIncrease = player.combatGetDamageIncrease,
    combatGetAffinity = player.combatGetAffinity,
    getTalentMastery = player.getTalentMastery,
    getMana = player.getMana,
    getMaxMana = player.getMaxMana,
    getStamina = player.getStamina,
    getMaxStamina = player.getMaxStamina,
    getEquilibrium = player.getEquilibrium,
    getMaxEquilibrium = player.getMaxEquilibrium,
    getVim = player.getVim,
    getMaxVim = player.getMaxVim,
    getPositive = player.getPositive,
    getMaxPositive = player.getMaxPositive,
    getNegative = player.getNegative,
    getMaxNegative = player.getMaxNegative,
    getHate = player.getHate,
    getMaxHate = player.getMaxHate,
    getFeedback = player.getFeedback,
    getMaxFeedback = player.getMaxFeedback,
    getInsanity = player.getInsanity,
    getMaxInsanity = player.getMaxInsanity,
    getMaxSteam = player.getMaxSteam,
    getMaxParadox = player.getMaxParadox,
    getMaxSoul = player.getMaxSoul,
}
local player_metatable = getmetatable(player)
setmetatable(player, {
    __index = function(t, k)
        if k == 'level' or k == 'max_life' or k == 'life' then
            spoilers.used[k] = true
            return spoilers.active['_' .. k]
        else
            return player_metatable.__index[k]
        end
    end
})
player.level = nil
player.max_life = nil
player.life = nil

local function deep_copy(value)
    if type(value) ~= 'table' then return value end
    local out = {}
    for k, v in pairs(value) do out[k] = deep_copy(v) end
    return out
end

local function derived_value(name)
    local ctx = spoilers.character
    return ctx and ctx.derived and ctx.derived[name] or nil
end

local function apply_character(req)
    req = req or {}
    local fields = req.player or {}
    local ctx = {
        player = fields,
        derived = req.derived or {},
        context_key = req.context_key or '',
        character_name = req.character_name or '',
        show_points = req.show_points and true or false,
        adept = req.adept and true or false,
    }
    local saved = {}

    local function save(target, key)
        saved[#saved+1] = { target = target, key = key, value = rawget(target, key) }
    end

    local function set_field(target, key, value)
        save(target, key)
        rawset(target, key, value)
    end

    local table_fields = {
        resists = true, resists_cap = true, resists_pen = true,
        inc_damage = true, damage_affinity = true, flat_damage_armor = true,
        stats = true, inc_stats = true, descriptor = true,
    }

    for key, value in pairs(fields) do
        if not table_fields[key] then
            set_field(player, key, deep_copy(value))
        end
    end

    if fields.stats then
        for stat, value in pairs(fields.stats) do
            local def = Actor.stats_def[stat]
            if def then set_field(player.stats, def.id, value) end
        end
    end
    if fields.inc_stats then
        for stat, value in pairs(fields.inc_stats) do
            local def = Actor.stats_def[stat]
            if def then set_field(player.inc_stats, def.id, value) end
        end
    end
    for _, field in ipairs({'resists', 'resists_cap', 'resists_pen', 'inc_damage', 'damage_affinity', 'flat_damage_armor'}) do
        if fields[field] ~= nil then set_field(player, field, deep_copy(fields[field])) end
    end
    if fields.descriptor ~= nil then set_field(player, 'descriptor', deep_copy(fields.descriptor)) end

    -- Adept is `all_talents_bonus_level = 1.5`, added to raw talent levels
    -- before mastery.  Applying the attribute also covers referenced talents.
    if ctx.adept then set_field(player, 'all_talents_bonus_level', 1.5) end

    spoilers.character = ctx

    return function()
        for i = #saved, 1, -1 do
            local item = saved[i]
            rawset(item.target, item.key, item.value)
        end
        spoilers.character = nil
    end
end

player.getStat = function(self, stat, scale, raw, no_inc)
    if spoilers.character then
        return base.getStat(self, stat, scale, raw, no_inc)
    end

    spoilers.used.stat = spoilers.used.stat or {}
    spoilers.used.stat[Actor.stats_def[stat].id] = true

    local val = spoilers.active.stat_power
    if no_inc then
        tip.util.logError("Unsupported use of getStat no_inc")
    end

    if scale then
        if not raw then
            val = math.floor(val * scale / self.stats_def[stat].max)
        else
            val = val * scale / self.stats_def[stat].max
        end
    end
    return val
end

player.combatAttack = function(self, weapon, ammo)
    if spoilers.character then
        local value = derived_value('attack')
        if value ~= nil then return value end
        if base.combatAttack then return base.combatAttack(self, weapon, ammo) end
        return 0
    end
    spoilers.used.attack = true
    return spoilers.active.stat_power
end

player.combatAttackRanged = function(self, weapon, ammo)
    if spoilers.character then
        local value = derived_value('attack_ranged')
        if value == nil then value = derived_value('attack') end
        if value ~= nil then return value end
        if base.combatAttackRanged then return base.combatAttackRanged(self, weapon, ammo) end
        return 0
    end
    if base.combatAttackRanged then return base.combatAttackRanged(self, weapon, ammo) end
    return spoilers.active.stat_power
end

player.combatPhysicalpower = function(self, mod, weapon, add)
    mod = mod or 1
    if spoilers.character then
        local value = derived_value('physicalpower')
        if value ~= nil then return (value + (add or 0)) * mod end
        if base.combatPhysicalpower then return base.combatPhysicalpower(self, mod, weapon, add) end
        return 0
    end
    if add then tip.util.logError("Unsupported add to combatPhysicalpower") end
    spoilers.used.physicalpower = true
    return spoilers.active.stat_power * mod
end

player.combatSpellpower = function(self, mod, add)
    mod = mod or 1
    if spoilers.character then
        local value = derived_value('spellpower')
        if value ~= nil then return (value + (add or 0)) * mod end
        if base.combatSpellpower then return base.combatSpellpower(self, mod, add) end
        return 0
    end
    if add then tip.util.logError("Unsupported add to combatSpellpower") end
    spoilers.used.spellpower = true
    return spoilers.active.stat_power * mod
end

player.combatMindpower = function(self, mod, add)
    mod = mod or 1
    if spoilers.character then
        local value = derived_value('mindpower')
        if value ~= nil then return (value + (add or 0)) * mod end
        if base.combatMindpower then return base.combatMindpower(self, mod, add) end
        return 0
    end
    if add then tip.util.logError("Unsupported add to combatMindpower") end
    spoilers.used.mindpower = true
    return spoilers.active.stat_power * mod
end

player.combatSteampower = function(self, mod, add)
    mod = mod or 1
    if spoilers.character then
        local value = derived_value('steampower')
        if value ~= nil then return (value + (add or 0)) * mod end
        if base.combatSteampower then return base.combatSteampower(self, mod, add) end
        return 0
    end
    if add then tip.util.logError("Unsupported add to combatSteampower") end
    spoilers.used.steampower = true
    return spoilers.active.stat_power * mod
end

player.combatPhysicalResist = function(self, fake, add)
    if spoilers.character then
        local value = derived_value('physical_save')
        if value ~= nil then return value + (add or 0) end
        if base.combatPhysicalResist then return base.combatPhysicalResist(self, fake, add) end
        return 0
    end
    spoilers.used.combat_physresist = true
    return spoilers.active.stat_power
end

player.combatSpellResist = function(self, fake, add)
    if spoilers.character then
        local value = derived_value('spell_save')
        if value ~= nil then return value + (add or 0) end
        if base.combatSpellResist then return base.combatSpellResist(self, fake, add) end
        return 0
    end
    spoilers.used.combat_spellresist = true
    return spoilers.active.stat_power
end

player.combatMentalResist = function(self, fake, add)
    if spoilers.character then
        local value = derived_value('mental_save')
        if value ~= nil then return value + (add or 0) end
        if base.combatMentalResist then return base.combatMentalResist(self, fake, add) end
        return 0
    end
    spoilers.used.combat_mentalresist = true
    return spoilers.active.stat_power
end

player.combatSpellCrit = function(self)
    if spoilers.character then
        local value = derived_value('spell_crit')
        if value ~= nil then return value end
        if base.combatSpellCrit then return base.combatSpellCrit(self) end
        return 0
    end
    if base.combatSpellCrit then return base.combatSpellCrit(self) end
    return 0
end

player.combatMindCrit = function(self, add)
    if spoilers.character then
        local value = derived_value('mind_crit')
        if value ~= nil then return value + (add or 0) end
        if base.combatMindCrit then return base.combatMindCrit(self, add) end
        return 0
    end
    if base.combatMindCrit then return base.combatMindCrit(self, add) end
    return 0
end

player.combatCrit = function(self, weapon)
    if spoilers.character then
        local value = derived_value('physical_crit')
        if value ~= nil then return value end
        if base.combatCrit then return base.combatCrit(self, weapon) end
        return 0
    end
    if base.combatCrit then return base.combatCrit(self, weapon) end
    return 0
end

player.combatDefense = function(self, fake, add)
    if spoilers.character then
        local value = derived_value('defense')
        if value ~= nil then return value + (add or 0) end
        if base.combatDefense then return base.combatDefense(self, fake, add) end
        return 0
    end
    if base.combatDefense then return base.combatDefense(self, fake, add) end
    return 0
end

player.combatDefenseRanged = function(self, fake, add)
    if spoilers.character then
        local value = derived_value('ranged_defense')
        if value ~= nil then return value + (add or 0) end
        if base.combatDefenseRanged then return base.combatDefenseRanged(self, fake, add) end
        return 0
    end
    if base.combatDefenseRanged then return base.combatDefenseRanged(self, fake, add) end
    return 0
end

player.combatArmor = function(self)
    if spoilers.character then
        local value = derived_value('armor')
        if value ~= nil then return value end
        if base.combatArmor then return base.combatArmor(self) end
        return 0
    end
    if base.combatArmor then return base.combatArmor(self) end
    return 0
end

player.combatArmorHardiness = function(self)
    if spoilers.character then
        local value = derived_value('armor_hardiness')
        if value ~= nil then return value end
        if base.combatArmorHardiness then return base.combatArmorHardiness(self) end
        return 0
    end
    if base.combatArmorHardiness then return base.combatArmorHardiness(self) end
    return 0
end

player.combatFatigue = function(self)
    if spoilers.character then
        local value = derived_value('fatigue')
        if value ~= nil then return value end
        if base.combatFatigue then return base.combatFatigue(self) end
        return 0
    end
    if base.combatFatigue then return base.combatFatigue(self) end
    return 0
end

local function derived_damage_value(name, kind)
    local table_value = spoilers.character and spoilers.character.derived and spoilers.character.derived[name]
    if not table_value then return nil end
    if table_value[kind] ~= nil then return table_value[kind] end
    if kind ~= 'all' and table_value.all ~= nil then return table_value.all end
    return nil
end

player.combatGetResist = function(self, kind)
    if spoilers.character then
        local value = derived_damage_value('resists', kind)
        if value ~= nil then return value end
        if base.combatGetResist then return base.combatGetResist(self, kind) end
        return 0
    end
    if base.combatGetResist then return base.combatGetResist(self, kind) end
    return 0
end

player.combatGetResistPen = function(self, kind, straight)
    if spoilers.character then
        local value = derived_damage_value('resist_pen', kind)
        if value ~= nil then return value end
        if base.combatGetResistPen then return base.combatGetResistPen(self, kind, straight) end
        return 0
    end
    if base.combatGetResistPen then return base.combatGetResistPen(self, kind, straight) end
    return 0
end

player.combatGetDamageIncrease = function(self, kind, straight)
    if spoilers.character then
        local value = derived_damage_value('damage_increase', kind)
        if value ~= nil then return value end
        if base.combatGetDamageIncrease then return base.combatGetDamageIncrease(self, kind, straight) end
        return 0
    end
    if base.combatGetDamageIncrease then return base.combatGetDamageIncrease(self, kind, straight) end
    return 0
end

player.combatGetAffinity = function(self, kind)
    if spoilers.character then
        local value = derived_damage_value('damage_affinity', kind)
        if value ~= nil then return value end
        if base.combatGetAffinity then return base.combatGetAffinity(self, kind) end
        return 0
    end
    if base.combatGetAffinity then return base.combatGetAffinity(self, kind) end
    return 0
end

player.combatShieldBlock = function(self)
    if spoilers.character then
        local value = derived_value('shield_block')
        if value ~= nil then return value end
        return 0
    end
    spoilers.used._shield_block = true
    return spoilers.active._shield_block
end

player.getParadox = function(self)
    if spoilers.character then
        local value = derived_value('paradox')
        if value == nil then value = rawget(player, 'paradox') end
        return value or 0
    end
    spoilers.used.paradox = true
    return spoilers.active.paradox
end

player.getPsi = function(self)
    if spoilers.character then
        local value = derived_value('psi')
        if value == nil then value = rawget(player, 'psi') end
        return value or 0
    end
    spoilers.used.psi = true
    return spoilers.active.psi
end

player.getMaxPsi = function(self)
    if spoilers.character then
        local value = derived_value('max_psi')
        if value == nil then value = rawget(player, 'max_psi') end
        return value or 100
    end
    spoilers.used.max_psi = true
    return spoilers.active.max_psi
end

player.getSteam = function(self)
    if spoilers.character then
        local value = derived_value('steam')
        if value == nil then value = rawget(player, 'steam') end
        return value or 0
    end
    spoilers.used.steam = true
    return spoilers.active.steam
end

player.isTalentActive = function() return false end
player.hasEffect = function() return false end
player.getSoul = function(self)
    if spoilers.character then
        local value = derived_value('soul')
        if value == nil then value = rawget(player, 'soul') end
        return value or math.huge
    end
    return math.huge
end

local function install_resource_getter(lua_name, field_name, base_name)
    local base_fn = base[base_name]
    player[lua_name] = function(self)
        if spoilers.character then
            local value = derived_value(field_name)
            if value == nil then value = rawget(player, field_name) end
            if value ~= nil then return value end
            if base_fn then return base_fn(self) end
            return 0
        end
        if base_fn then return base_fn(self) end
        return 0
    end
end

for _, spec in ipairs({
    { 'getMana', 'mana' },
    { 'getMaxMana', 'max_mana' },
    { 'getStamina', 'stamina' },
    { 'getMaxStamina', 'max_stamina' },
    { 'getEquilibrium', 'equilibrium' },
    { 'getMaxEquilibrium', 'max_equilibrium' },
    { 'getVim', 'vim' },
    { 'getMaxVim', 'max_vim' },
    { 'getPositive', 'positive' },
    { 'getMaxPositive', 'max_positive' },
    { 'getNegative', 'negative' },
    { 'getMaxNegative', 'max_negative' },
    { 'getHate', 'hate' },
    { 'getMaxHate', 'max_hate' },
    { 'getFeedback', 'feedback' },
    { 'getMaxFeedback', 'max_feedback' },
    { 'getInsanity', 'insanity' },
    { 'getMaxInsanity', 'max_insanity' },
    { 'getMaxSteam', 'max_steam' },
    { 'getMaxParadox', 'max_paradox' },
    { 'getMaxSoul', 'max_soul' },
}) do
    install_resource_getter(spec[1], spec[2], spec[1])
end

player.knowTalent = function(self, id)
    if type(id) == 'table' then id = id.id end
    if spoilers.character then
        if id == spoilers.active.talent_id and (spoilers.active.effective_level or 0) > 0 then return true end
        return (self.talents and self.talents[id] or 0) > 0
    end
    return false
end

player.getTalentMastery = function(self, t)
    if spoilers.character and t then
        local tid = type(t) == 'table' and t.id or t
        if tid == spoilers.active.talent_id then return spoilers.active.mastery end
    end
    if base.getTalentMastery then return base.getTalentMastery(self, t) end
    return 1
end

player.getInscriptionData = function()
    return {
        inc_stat = 0,
        range = 0,
        power = 0,
        dur = 0,
        heal = 0,
        effects = 0,
        speed = 0,
        heal_factor = 0,
        turns = 0,
        die_at = 0,
        mana = 0,
        apply = 0,
        radius = 0,
        reduction = 0,
        resist = 0,
        move = 0,
        shield = 0,
        blocks = 0,
        threshold = 0,
        inheritance = 0,
        wards = {},
        what = { ["physical, mental, or magical"] = true },
        cooldown_mod = 100,
    }
end

player.getTalentLevel = function(self, id)
    if type(id) == "table" then id = id.id end
    if id == spoilers.active.talent_id then
        spoilers.used.talent = true
        spoilers.used.mastery = true
        if spoilers.character then
            return spoilers.active.effective_level or 0
        end
        return spoilers.active.talent_level * spoilers.active.mastery
    elseif spoilers.talent_passthrough[spoilers.active.talent_id] and spoilers.talent_passthrough[spoilers.active.talent_id][id] then
        return ActorTalents.getTalentLevel(player, id)
    elseif spoilers.character then
        return ActorTalents.getTalentLevel(player, id)
    else
        return 0
    end
end

player.getTalentLevelRaw = function(self, id)
    if type(id) == "table" then id = id.id end
    if id == spoilers.active.talent_id then
        spoilers.used.talent = true
        if spoilers.character then
            return spoilers.active.raw_level or 0
        end
        return spoilers.active.talent_level
    elseif spoilers.talent_passthrough[spoilers.active.talent_id] and spoilers.talent_passthrough[spoilers.active.talent_id][id] then
        return ActorTalents.getTalentLevelRaw(player, id)
    elseif spoilers.character and self.talents then
        return self.talents[id] or 0
    else
        return 0
    end
end

-- for possessors
player.bodies_storage = {}

-- Overrides data/talents/psionic/psionic.lua.  TODO: Can we incorporate this at all?
function getGemLevel()
    return 0
end

require 'tip.utils'

function getByTalentLevel(actor, f)
    local result = {}

    spoilers.used = {}
    if spoilers.character then
        if spoilers.character.show_points and not spoilers.active.point_variant then
            local saved_raw = spoilers.active.raw_level
            local saved_effective = spoilers.active.effective_level
            local mastery = spoilers.active.mastery
            local adept_bonus = spoilers.character.adept and 1.5 * mastery or 0
            local point_results = {}
            for i = 1, 5 do
                spoilers.active.raw_level = i
                spoilers.active.effective_level = i * mastery + adept_bonus
                local this_result = f()
                if this_result then point_results[#point_results+1] = tostring(this_result) end
            end
            spoilers.active.raw_level = saved_raw
            spoilers.active.effective_level = saved_effective

            if next(point_results) == nil then
                return nil
            elseif table.allSame(point_results) then
                return point_results[1]
            else
                return spoilers:formatPointResults(point_results):gsub('\r', '<br>')
            end
        end
        local this_result = f()
        if this_result then return tostring(this_result) end
        return nil
    end

    for i, v in ipairs(spoilers.all_active) do
        table.merge(spoilers.active, v)
        local this_result = f()
        if this_result then result[#result+1] = tostring(this_result) end
    end
    table.merge(spoilers.active, spoilers.default_active)

    if next(result) == nil then
        return nil
    elseif table.allSame(result) and not spoilers:usedParadoxOnly() then
        assert(next(spoilers.used) == nil)
        return result[1]
    else
        return spoilers:formatResults(result):gsub('\r', '<br>')
    end
end

function getvalByTalentLevel(val, actor, t, converter)
    if type(val) == "function" then
        if not converter then converter = function(v) return v end end
        return getByTalentLevel(actor, function() return converter(val(actor, t)) end)
    else
        return val
    end
end

function getTalentReqDesc(player, t, tlev)
    local new_require = {}
    local req = t.require
    spoilers.used = {}
    if type(req) == "function" then req = req(player, t) end
    if req.level then
        local v = util.getval(req.level, tlev)
        if #new_require > 0 then new_require[#new_require+1] = ', ' end
        new_require[#new_require+1] = ("Level %d"):format(v)
    end
    if req.stat then
        for s, v in pairs(req.stat) do
            v = util.getval(v, tlev)
            if spoilers.used.stat then
                local stat = {}
                for k, s2 in pairs(spoilers.used.stat or {}) do
                    stat[#stat+1] = Actor.stats_def[k].short_name:capitalize()
                end
                if #new_require > 0 then new_require[#new_require+1] = ', ' end
                new_require[#new_require+1] = ("%s %d"):format(table.concat(stat, " or "), v)
            else
                if #new_require > 0 then new_require[#new_require+1] = ', ' end
                new_require[#new_require+1] = ("%s %d"):format(player.stats_def[s].short_name:capitalize(), v)
            end
        end
    end
    if req.special then
        if #new_require > 0 then new_require[#new_require+1] = '; ' end
        local desc = req.special.desc
        desc = desc:gsub('#{italic}#', tip.util.fontToSpan('italic')):gsub('#{normal}#', tip.util.closeFontSpan())
        new_require[#new_require+1] = desc
    end
    if req.talent then
        for _, tid in ipairs(req.talent) do
            if type(tid) == "table" then
                if #new_require > 0 then new_require[#new_require+1] = ', ' end
                new_require[#new_require+1] = ("Talent %s (%d)"):format(player:getTalentFromId(tid[1]).name, tid[2])
            else
                if #new_require > 0 then new_require[#new_require+1] = ', ' end
                new_require[#new_require+1] = ("Talent %s"):format(player:getTalentFromId(tid).name)
            end
        end
    end
    return table.concat(new_require)
end

function shouldSkipTalent(t)
    return spoilers.blacklist_talent[t.id] or
        (t.hide == 'always' and t.id ~= 'T_ATTACK') or
        (t.is_inscription and t.id:match('.+_[2-9]')) or
        shouldSkipPsiTalent(t)
end

function shouldSkipPsiTalent(t)
    return t.hide == true and t.type[1]:starts("psionic/") and t.autolearn_mindslayer
end

local function clone_player_talents()
    for tid, orig_t in pairs(Actor.talents_def) do
        player[tid] = table.clone(orig_t)
    end
end

local function render_talent(tid, mastery, opts)
    opts = opts or {}
    local orig_t = Actor.talents_def[tid]
    if not orig_t then return nil, "unknown talent: " .. tostring(tid) end

    spoilers.active.mastery = mastery
    local t0 = os.clock()
    local t = table.clone(orig_t)
    spoilers.active.talent_id = tid

    -- Headless renders have no birth pass.  Preserve a caller-supplied raw
    -- material selector, otherwise supply a deterministic neutral default for
    -- info functions that branch on it.
    local saved_vessel_material = rawget(player, 'vessel_material')
    if saved_vessel_material == nil then
        rawset(player, 'vessel_material', 'steel')
    end

    spoilers.active.alt_talent = false
    spoilers.active.alt_talent_fake_id = nil
    if spoilers.alt_talent[tid] then
        spoilers.active.talent_id = spoilers.alt_talent[tid]
        spoilers.active.alt_talent = true
    end
    if spoilers.alt_talent_type[t.type[1]] then
        spoilers.active.talent_id = spoilers.alt_talent_type[t.type[1]]
        spoilers.active.alt_talent = true
    end
    if t.name:starts('Jumpgate') then
        spoilers.active.talent_id = Actor.T_JUMPGATE_TELEPORT
        spoilers.active.alt_talent = true
        spoilers.active.alt_talent_fake_id = Actor.T_JUMPGATE
    end
    if tid == 'T_ARMOUR_TRAINING' then
        player.inven[player.INVEN_BODY][1] = { subtype = "heavy" }
    end
    if tid == 'T_SKIRMISHER_THROAT_SMASHER' then
        player.inven[player.INVEN_MAINHAND][1] = { combat = { range=spoilers.active._archery_range }, archery = 'sling', archery_kind = 'sling' }
        player.inven[player.INVEN_QUIVER][1] = { combat = {}, archery_ammo = 'sling' }
    end

    local info_text = {}
    local info_errors = {}
    spoilers.used = {}
    if spoilers.character then
        if spoilers.character.show_points then
            local saved_raw = spoilers.active.raw_level
            local saved_effective = spoilers.active.effective_level
            local mastery = spoilers.active.mastery
            local adept_bonus = spoilers.character.adept and 1.5 * mastery or 0
            local ids = { tid }
            if spoilers.active.talent_id ~= tid then ids[#ids+1] = spoilers.active.talent_id end
            local saved_talents = {}
            for _, id in ipairs(ids) do
                saved_talents[id] = { present = player.talents[id] ~= nil, value = player.talents[id] }
            end

            spoilers.active.point_variant = true
            for i = 1, 5 do
                for _, id in ipairs(ids) do player.talents[id] = i end
                spoilers.active.raw_level = i
                spoilers.active.effective_level = i * mastery + adept_bonus
                local status, err = pcall(function()
                    info_text[i] = t.info(player, t):escapeHtml():toTString():tokenize(" ()[]")
                end)
                if not status then
                    info_text[i] = 'Error while processing.'
                    info_errors[#info_errors+1] = tostring(err)
                    io.stderr:write(("Error while processing %s: %s\n"):format(tid, tostring(err)))
                end
            end
            spoilers.active.point_variant = nil
            for id, saved in pairs(saved_talents) do
                player.talents[id] = saved.present and saved.value or nil
            end
            spoilers.active.raw_level = saved_raw
            spoilers.active.effective_level = saved_effective

            t.info_text = tip.util.multiDiff(info_text, function(s, res)
                for i = 1, #s do
                    s[i] = s[i]:gsub("(%d%d+)%.(%d)%d*", function(a, b) return tonumber(b) >= 5 and tostring(tonumber(a) + 1) or a end)
                end
                res:add(spoilers:formatPointResults(s))
            end):toString()
        else
            local status, err = pcall(function()
                info_text[1] = t.info(player, t):escapeHtml():toTString():tokenize(" ()[]")
            end)
            if not status then
                info_text[1] = 'Error while processing.'
                info_errors[#info_errors+1] = tostring(err)
                io.stderr:write(("Error while processing %s: %s\n"):format(tid, tostring(err)))
            end
            t.info_text = info_text[1]
            if type(t.info_text) == 'table' then
                t.info_text = t.info_text:toString()
            elseif type(t.info_text) ~= 'string' then
                info_errors[#info_errors+1] = 'info returned ' .. type(t.info_text)
                io.stderr:write(("Bad info text for %s: %s\n"):format(tid, type(t.info_text)))
                t.info_text = ''
            end
        end
    else
        for i, v in ipairs(spoilers.all_active) do
            table.merge(spoilers.active, v)
            local status, err = pcall(function()
                info_text[i] = t.info(player, t):escapeHtml():toTString():tokenize(" ()[]")
            end)

            if not status then
                info_text[i] = 'Error while processing.'
                info_errors[#info_errors+1] = tostring(err)
                io.stderr:write(("Error while processing %s: %s\n"):format(tid, tostring(err)))
            end
        end
        table.merge(spoilers.active, spoilers.default_active)

        t.info_text = tip.util.multiDiff(info_text, function(s, res)
            for i = 1, #s do
                s[i] = s[i]:gsub("(%d%d+)%.(%d)%d*", function(a, b) return tonumber(b) >= 5 and tostring(tonumber(a) + 1) or a end)
            end
            res:add(spoilers:formatResults(s, res))
        end):toString()
    end

    if saved_vessel_material == nil then
        rawset(player, 'vessel_material', nil)
    end
    if not spoilers.character and t.id == Actor.T_EXTRACT_GEMS then
        spoilers.active.talent_level = 5
        t.info_text = t.info(player, t):escapeHtml()
        spoilers.active.talent_level = nil
    end
    if tid == 'T_ARMOUR_TRAINING' then
        player.inven[player.INVEN_BODY][1] = nil
        t.info_text = t.info_text:gsub(' with your current body armour', ', assuming heavy mail armour')
    end
    if tid == 'T_SKIRMISHER_THROAT_SMASHER' then
        player.inven[player.INVEN_MAINHAND][1] = nil
        player.inven[player.INVEN_QUIVER][1] = nil
    end

    t.info_text = t.info_text:gsub('%., ', ", ")
    t.info_text = t.info_text:gsub(',, ', ", ")
    t.info_text = t.info_text:gsub('\n[lL]evel %d+ *[-:][^\n]+', function(s) return '<li>' .. s:sub(2) .. '</li>' end)
    t.info_text = t.info_text:gsub('\nAt level %d+:[^\n]+', function(s) return '<li>' .. s:sub(2) .. '</li>' end)
    t.info_text = t.info_text:gsub('\n[-*][^\n]+', function(s) return '<li>' .. s:sub(3) .. '</li>' end)
    t.info_text = '<p>' .. t.info_text:gsub("\n", "</p><p>") .. '</p>'
    t.info_text = t.info_text:gsub("\r", "<br>")
    t.info_text = t.info_text:gsub('([^>])<li>', function(s) return s .. '</p><ul><li>' end)
    t.info_text = t.info_text:gsub('</li></p>', '</li></ul>')
    t.info_text = t.info_text:gsub('%-%-', '&mdash;')
    t.info_text = t.info_text:gsub('%.%.%.', '&hellip;')
    t.info_text = t.info_text:gsub('#{bold}#', tip.util.fontToSpan('bold'))
    t.info_text = t.info_text:gsub('#{italic}#', tip.util.fontToSpan('italic'))
    t.info_text = t.info_text:gsub('#{underline}#', tip.util.fontToSpan('underline'))
    t.info_text = t.info_text:gsub('#{normal}#', '</span></span>')
    t.info_text = t.info_text:gsub('#LAST#', '</span></span>')
    t.info_text = t.info_text:gsub('#([A-Z0-9_]+)#', tip.util.colorNameToSpan)

    t.mode = t.mode or "activated"

    if t.mode ~= "passive" then
        if orig_t.range == Actor.talents_def[Actor.T_SHOOT].range then
            t.range = "archery"
        else
            t.range = getByTalentLevel(player, function() return ("%.1f"):format(player:getTalentRange(t)) end)
            if t.range == 1 or t.range == "1" or t.range == "1.0" then t.range = "melee/personal" end
        end

        if not player.getTalentSpeed then
            if t.no_energy and type(t.no_energy) == "boolean" and t.no_energy == true then
                t.use_speed = "Instant"
            else
                t.use_speed = "1 turn"
            end
        else
            local uspeed = "Full Turn"
            local no_energy = util.getval(t.no_energy, player, t)
            local display_speed = util.getval(t.display_speed, player, t)
            if display_speed then
                uspeed = display_speed
            elseif no_energy and type(no_energy) == "boolean" and no_energy == true then
                uspeed = spoilers.character and "Instant (0% of a turn)" or "Instant"
            else
                local speed = player:getTalentSpeed(t)
                local speed_type = player:getTalentSpeedType(t)
                if type(speed_type) == "string" then
                    speed_type = speed_type:capitalize()
                else
                    speed_type = 'Special'
                end
                if spoilers.character then
                    uspeed = ("%s (%d%% of a turn)"):format(speed_type, math.floor(speed * 100 + 0.5))
                else
                    uspeed = speed_type
                end
            end
            t.use_speed = uspeed
        end
    end

    t.cooldown = getvalByTalentLevel(t.cooldown, player, t, function(v) return v and math.ceil(v) or v end)

    local cost = {}
    for i, v in ipairs(tip.raw_resources) do
        if t[v] and type(t[v]) ~= 'function' then
            local c = getvalByTalentLevel(t[v], player, t)
            if c then
                cost[#cost+1] = string.format("%s %s", c, tip.resources[v])
            end
        end
    end
    if #cost > 0 then t.cost = table.concat(cost, ", ") end

    if t.image then t.image = t.image:gsub("talents/", "") end

    if t.require then
        local new_require = {}
        for tlev = 1, t.points do
            new_require[#new_require+1] = getTalentReqDesc(player, t, tlev)
        end
        t.require = new_require
        t.multi_require = t.points > 1
    end

    if t._dlc then
        local dlc = tip.dlc[t._dlc]
        t._dlc_name = dlc and dlc.long_name or t._dlc
    end

    local d = t.old_info and debug.getinfo(t.old_info) or tip.util.getinfo_upvalue(t.info, 'info')
    if d then
        t.source_code = tip.util.resolveSource(d)
    end

    return t, info_errors, os.clock() - t0
end

local index = {}
local category_names = {}

local function build_index()
    for tid, t in pairs(Actor.talents_def) do
        if not shouldSkipTalent(t) then
            local cat = Actor.talents_types_def[t.type[1]]
            index[tid] = {
                id = tid,
                name = t.name,
                type = { t.type[1], t.type[2] },
                category = cat and cat.name or nil,
                points = t.points,
                image = t.image and t.image:gsub("talents/", "") or nil,
            }
            if cat then category_names[cat.name] = cat.name end
        end
    end
end

clone_player_talents()
build_index()

local cache = {}
local cache_order = {}
local cache_hits = 0
local cache_misses = 0
local MAX_CACHE = 5000

local function normalize_mastery(value, allow_any)
    if value == nil then value = allow_any and 1.0 or 1.3 end
    local n = tonumber(value)
    if not n then return nil end
    if allow_any then
        if n <= 0 or n > 10 then return nil end
        return n
    end
    for _, m in ipairs(masteries) do
        if math.abs(m - n) < 0.0001 then return m end
    end
    return nil
end

local function cache_get(key)
    local hit = cache[key]
    if not hit then return nil end
    cache_hits = cache_hits + 1
    local copy = {}
    for k, v in pairs(hit) do copy[k] = v end
    return copy
end

local function cache_put(key, value)
    if cache[key] == nil then
        if #cache_order >= MAX_CACHE then
            local old = table.remove(cache_order, 1)
            cache[old] = nil
        end
        cache_order[#cache_order + 1] = key
    end
    cache[key] = value
end

local function serialize_talent(t)
    local out = {
        id = t.id,
        name = t.name,
        description = t.info_text,
        type = { t.type[1], t.type[2] },
        mode = t.mode,
        points = t.points,
        no_unlearn_last = t.no_unlearn_last or nil,
    }
    if t.require then out.require = t.require end
    if t.multi_require then out.multi_require = true end
    if t.range then out.range = t.range end
    if t.cooldown then out.cooldown = t.cooldown end
    if t.cost then out.cost = t.cost end
    if t.use_speed then out.use_speed = t.use_speed end
    if t.image then out.image = t.image end
    if t.source_code then out.source_code = t.source_code end
    if t._dlc then out.dlc = t._dlc_name or t._dlc end
    return out
end

local M = {}

M.masteries = masteries

function M.list(query)
    query = query or {}
    local q = query.q and query.q:lower() or nil
    local type_prefix = query.type and query.type:lower() or nil
    local result = {}
    for tid, item in pairs(index) do
        local include = true
        if q and not (item.name:lower():find(q, 1, true) or tid:lower():find(q, 1, true)) then
            include = false
        end
        if include and type_prefix and not item.type[1]:lower():starts(type_prefix) then
            include = false
        end
        if include then result[#result+1] = item end
    end
    table.sort(result, function(a, b) return a.name:upper() < b.name:upper() end)
    return result
end

function M.get(id)
    id = tostring(id or ''):upper()
    return index[id]
end

local function describe_internal(id, opts)
    id = tostring(id or ''):upper()
    local item = index[id]
    if not item then return nil, "unknown talent: " .. id end

    local character_mode = spoilers.character ~= nil
    local mastery = normalize_mastery(opts.mastery, character_mode)
    if not mastery then
        if character_mode then
            return nil, "invalid mastery; expected a number greater than 0 and at most 10"
        end
        return nil, "invalid mastery; expected one of: " .. table.concat(masteries, ", ")
    end

    local effective_level = nil
    local raw_level = nil
    if character_mode then
        effective_level = tonumber(opts.effective_level)
        raw_level = tonumber(opts.raw_level)
        if effective_level == nil and raw_level == nil then effective_level = 1.0 end
        if effective_level == nil then effective_level = raw_level * mastery end
        if raw_level == nil then raw_level = effective_level / mastery end
        if effective_level < 0 or effective_level > 1000 then
            return nil, "effective_level must be between 0 and 1000"
        end
        if raw_level < 0 or raw_level > 1000 then
            return nil, "raw_level must be between 0 and 1000"
        end
        -- Callers that omit effective_level get the Adept bonus here.  When
        -- effective_level is supplied it is authoritative (the UI includes
        -- the bonus itself so its point inputs stay consistent).
        if opts.adept and opts.effective_level == nil then
            effective_level = effective_level + 1.5 * mastery
        end
    end

    local key
    local cacheable = true
    if character_mode then
        if not opts.context_key or opts.context_key == '' then
            cacheable = false
        else
            key = table.concat({
                id, tostring(mastery), tostring(effective_level), tostring(raw_level),
                opts.show_points and 'points' or 'single',
                opts.adept and 'adept' or 'normal',
                opts.character_name or '',
                opts.context_key,
            }, '|')
        end
    else
        key = id .. '|' .. tostring(mastery)
    end

    if cacheable then
        local cached = cache_get(key)
        if cached then return cached end
    end

    cache_misses = cache_misses + 1
    local orig_t = Actor.talents_def[id]
    local category = orig_t and orig_t.type[1] or nil
    local old_mastery_bonus
    if character_mode and category then
        old_mastery_bonus = player.talents_types_mastery[category]
        player.talents_types_mastery[category] = mastery - 1
    end
    local saved_talents = {}
    if character_mode and orig_t then
        local target_ids = { id }
        local active_id = id
        if spoilers.alt_talent[id] then active_id = spoilers.alt_talent[id] end
        if category and spoilers.alt_talent_type[category] then active_id = spoilers.alt_talent_type[category] end
        if orig_t.name and orig_t.name:starts('Jumpgate') then active_id = Actor.T_JUMPGATE_TELEPORT end
        target_ids[#target_ids + 1] = active_id
        for _, target_id in ipairs(target_ids) do
            if saved_talents[target_id] == nil then
                saved_talents[target_id] = { present = player.talents[target_id] ~= nil, value = player.talents[target_id] }
                player.talents[target_id] = raw_level
            end
        end
    end
    if character_mode then
        spoilers.active.effective_level = effective_level
        spoilers.active.raw_level = raw_level
    end

    local ok, t, errors, elapsed = pcall(render_talent, id, mastery, opts)

    if character_mode then
        for target_id, saved in pairs(saved_talents) do
            player.talents[target_id] = saved.present and saved.value or nil
        end
        if category then player.talents_types_mastery[category] = old_mastery_bonus end
        spoilers.active.effective_level = nil
        spoilers.active.raw_level = nil
    end

    if not ok then
        return nil, tostring(t)
    end
    if not t then return nil, tostring(errors or 'failed to render talent') end

    local out = serialize_talent(t)
    out.mastery = mastery
    if character_mode then
        out.effective_level = effective_level
        out.raw_level = raw_level
        if opts.show_points then out.show_points = true end
        if opts.adept then out.adept = true end
    end
    out.generated_ms = math.floor((elapsed or 0) * 1000 + 0.5)
    if errors and #errors > 0 then
        out.warnings = errors
    end
    if cacheable then cache_put(key, out) end
    return out
end

function M.describe(id, mastery_or_opts)
    local opts
    if type(mastery_or_opts) == 'table' then
        opts = mastery_or_opts
    else
        opts = { mastery = mastery_or_opts }
    end

    local restore = nil
    if opts.player or opts.derived or opts.context_key or opts.effective_level or opts.raw_level or opts.show_points or opts.adept or opts.character_name then
        restore = apply_character(opts)
    end

    local result, err = describe_internal(id, opts)
    if restore then restore() end
    return result, err
end

function M.describe_many(req)
    req = req or {}
    local restore = apply_character(req)
    local results = {}
    local ok, err = pcall(function()
        for _, item in ipairs(req.talents or {}) do
            local id = tostring(item.id or item.talent or ''):upper()
            local opts = {
                mastery = item.mastery,
                effective_level = item.effective_level,
                raw_level = item.raw_level,
                show_points = req.show_points,
                adept = req.adept,
                character_name = req.character_name,
                context_key = req.context_key,
            }
            local talent, render_err = describe_internal(id, opts)
            if talent then
                results[#results + 1] = { id = id, ok = true, talent = talent }
            else
                results[#results + 1] = { id = id, ok = false, error = render_err or 'failed to render talent' }
            end
        end
    end)
    restore()
    if not ok then return nil, err end
    return results
end

function M.stats()
    local n = 0
    for _ in pairs(index) do n = n + 1 end
    local c = 0
    for _ in pairs(cache) do c = c + 1 end
    return {
        talents = n,
        cached_descriptions = c,
        cache_hits = cache_hits,
        cache_misses = cache_misses,
        cache_limit = MAX_CACHE,
        masteries = masteries,
    }
end

function M.categories()
    local result = {}
    for name in pairs(category_names) do result[#result+1] = name end
    table.sort(result)
    return result
end

return M
