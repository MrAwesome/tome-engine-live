-- Talent description generator for the live REST service.
--
-- Derived from tometips/talent_spoilers.lua.  The original script renders every
-- talent at every mastery and writes JSON files; this module keeps the engine
-- loaded and renders one talent/mastery on demand.

require 'tip.engine'

local Actor = require 'mod.class.Actor'
local ActorTalents = require 'engine.interface.ActorTalents'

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

        return (self:usedParadoxOnly() and "Value for\r" or "Values for\r") .. table.concat(msg, ",\r"), css_class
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

player.getStat = function(self, stat, scale, raw, no_inc)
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
    spoilers.used.attack = true
    return spoilers.active.stat_power
end

player.combatPhysicalpower = function(self, mod, weapon, add)
    mod = mod or 1
    if add then tip.util.logError("Unsupported add to combatPhysicalpower") end
    spoilers.used.physicalpower = true
    return spoilers.active.stat_power * mod
end

player.combatSpellpower = function(self, mod, add)
    mod = mod or 1
    if add then tip.util.logError("Unsupported add to combatSpellpower") end
    spoilers.used.spellpower = true
    return spoilers.active.stat_power * mod
end

player.combatMindpower = function(self, mod, add)
    mod = mod or 1
    if add then tip.util.logError("Unsupported add to combatMindpower") end
    spoilers.used.mindpower = true
    return spoilers.active.stat_power * mod
end

player.combatSteampower = function(self, mod, add)
    mod = mod or 1
    if add then tip.util.logError("Unsupported add to combatSteampower") end
    spoilers.used.steampower = true
    return spoilers.active.stat_power * mod
end

player.combatPhysicalResist = function(self, fake)
    spoilers.used.combat_physresist = true
    return spoilers.active.stat_power
end

player.combatSpellResist = function(self, fake)
    spoilers.used.combat_spellresist = true
    return spoilers.active.stat_power
end

player.combatMentalResist = function(self, fake)
    spoilers.used.combat_mentalresist = true
    return spoilers.active.stat_power
end

player.combatShieldBlock = function(self)
    spoilers.used._shield_block = true
    return spoilers.active._shield_block
end

player.getParadox = function(self)
    spoilers.used.paradox = true
    return spoilers.active.paradox
end

player.getPsi = function(self)
    spoilers.used.psi = true
    return spoilers.active.psi
end

player.getMaxPsi = function(self)
    spoilers.used.max_psi = true
    return spoilers.active.max_psi
end

player.getSteam = function(self)
    spoilers.used.steam = true
    return spoilers.active.steam
end

player.isTalentActive = function() return false end
player.hasEffect = function() return false end
player.getSoul = function() return math.huge end
player.knowTalent = function() return false end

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
        return spoilers.active.talent_level * spoilers.active.mastery
    elseif spoilers.talent_passthrough[spoilers.active.talent_id] and spoilers.talent_passthrough[spoilers.active.talent_id][id] then
        return ActorTalents.getTalentLevel(player, id)
    else
        return 0
    end
end

player.getTalentLevelRaw = function(self, id)
    if type(id) == "table" then id = id.id end
    if id == spoilers.active.talent_id then
        spoilers.used.talent = true
        return spoilers.active.talent_level
    elseif spoilers.talent_passthrough[spoilers.active.talent_id] and spoilers.talent_passthrough[spoilers.active.talent_id][id] then
        return ActorTalents.getTalentLevelRaw(player, id)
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

local function render_talent(tid, mastery)
    local orig_t = Actor.talents_def[tid]
    if not orig_t then return nil, "unknown talent: " .. tostring(tid) end

    spoilers.active.mastery = mastery
    local t0 = os.clock()
    local t = table.clone(orig_t)
    spoilers.active.talent_id = tid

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

    if t.id == Actor.T_EXTRACT_GEMS then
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
                uspeed = "Instant"
            else
                local speed = player:getTalentSpeed(t)
                local speed_type = player:getTalentSpeedType(t)
                if type(speed_type) == "string" then
                    speed_type = speed_type:capitalize()
                else
                    speed_type = 'Special'
                end
                uspeed = speed_type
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
local cache_hits = 0
local cache_misses = 0

local function normalize_mastery(value)
    if value == nil then value = 1.3 end
    local n = tonumber(value)
    if not n then return nil end
    for _, m in ipairs(masteries) do
        if math.abs(m - n) < 0.0001 then return m end
    end
    return nil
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

function M.describe(id, mastery)
    id = tostring(id or ''):upper()
    local item = index[id]
    if not item then return nil, "unknown talent: " .. id end

    mastery = normalize_mastery(mastery)
    if not mastery then
        return nil, "invalid mastery; expected one of: " .. table.concat(masteries, ", ")
    end

    local key = id .. '|' .. tostring(mastery)
    if cache[key] then
        cache_hits = cache_hits + 1
        local hit = {}
        for k, v in pairs(cache[key]) do hit[k] = v end
        return hit
    end

    cache_misses = cache_misses + 1
    local ok, t, errors, elapsed = pcall(render_talent, id, mastery)
    if not ok then
        return nil, tostring(t)
    end
    if not t then return nil, tostring(errors or 'failed to render talent') end

    local out = serialize_talent(t)
    out.mastery = mastery
    out.generated_ms = math.floor((elapsed or 0) * 1000 + 0.5)
    if errors and #errors > 0 then
        out.warnings = errors
    end
    cache[key] = out
    return out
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
