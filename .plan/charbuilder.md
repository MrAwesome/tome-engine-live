I think I'd like to take what we've learned so far and try a fresh new interface from scratch.

The idea is that it's a character creation/modification interface similar to the talent screen and the charsheet in game, while still allowing users to just search talents tometips style if they don't care about all of that (or just need a quick lookup).

We'd have at least five tabs: character creation/import, charsheet (same subtabs as in game), talents (subtabs only on mobile / narrow screen?), prodigies, talent search, and options.

I'd like the interface to be useful for tometips-style talent searching by default (like we load straight into talent search with the textbox selected, over the "Browse" subtab, but the char import/creation/modification should be easily available).

## Creation/Import

The creation/import bit of the previous interface worked well, the left panel was just overloaded trying to be both stats and import. We'll want to also present the option to use a preset as a template, or "start a new character". We want the UI for this to be slick, not convoluted.

We'll want a text input 

Once a class/race is selected, we should populate the talents list with all talent categories for that class/race, and (by default) limit the talents search just to talents available to that character.

## Charsheet

The charsheet tab should be as similar to the in-game one as possible, but with values in textboxes so they can be overridden by the user. This includes player level? (Although I don't think the tome engine has any support for player level going down, does it? I guess for us it's not too much of a problem since we can just recreate the char quickly, right?)

## Talents

I'd like to be able to "put points" into talents and prodigies, and take them back out. The talent screen interface in ToME is pretty nice, just left click on the talent icon to add points and right click to take them out. (Unfortunately that won't work well on mobile, so we'll need another solution there. Maybe long press? Have a better idea?) There's just a "_/5" under each talent icon indicating the number of points in it.

The talent screen in tome has 4 panels: stat points on the left, then class talents (grouped by category, 4 talents per cat), then generic talents (same, although one special category can have 6-7 talents), then a panel showing info on whichever talent is currently being hovered over. This also will not display well on mobile. We'd have to think about both portrait and landscape too... 

Maybe tabs for stats/class/generic, with a panel showing talent/stat/category info, and when you (click on mobile, hover on desktop - and remember to take large screen touchscreen/tablets into account) one of those things it loads their description into the panel and gives a big -/+ button somewhere convenient above/below/inside that panel that you can click to add/remove points/mastery. (Remember only 0.2 mastery can ever be added to a category, so just one up/down available there).

There should be a very slight delay before hover tries to change the displayed talents in the description panel. This value can be a configurable option.

## Prodigies

## Search

Talent search on default preset should be the default view. We can have talent values for presets cached since they will not change between game versions. When viewing a preset, all non-NPC non-`other` talents (anything a player can normally learn through their class/race, or an item) should be available in search. Talents in that view should show up grouped by category, but only if the category has 8 or fewer members - otherwise we should just show matching talents.

Talent category name or talent name should match search.

Possessor is special, can you look into what talents become available to it via possessed enemies?

Presets:
Early-game: 10 in all stats
Mid-game: 35 in all stats?
Late-game: 100 in all stats (default preset, for tometips compatibility in what we display)

There should be a "Browse" subtab under search, with sections for:
1) for presets:
    a) all races
    b) all 

## Convenience

There are several options that should be available easily from the search (subtab for "tweaks"/"quick changes"/something? no idea the right name, no idea the right UI style. would love input.).

* Adept: Checkbox, should immediately learn/unlearn the Adept prodigy (note that passives have a bug with this, see the Adept Passive Fix addon: https://te4.org/games/addons/tome/adept_passive_fix )
* Antimagic

If the player knows `is: spell` talents, the Antimagic 

## Talent/Category Results

For any talent, there should be a 3-dot context menu offering: Learn (if not known), "Set Exact Effective TL", 

If a talent is known, 

For any category, zzzzzzzzzzzz

## Performance

We should keep talent descriptions/info in memory so that we can load search / talent page results very quickly without needing to reload from the server on every display change. (But any changes to any stat/talent/point/whatever that could potentially change description/etc values should trigger a reload.)

Remember that changing talents can change player stats/attributes as well, so if anything changes, we need to re-fetch all of our player data from the engine. We can fetch in the background, so we don't need to slow down or blank the interface immediately on change.

## Masteries

When a new class is selected, we need to set the masteries for its categories to their correct values (e.g. Throwing Knives on Rogue vs. Marauder), and make any default point allocations (this part doesn't matter much, but on some characters there are mandatory talents like the first point in Solipsism on Solipsist)

(When we import from the vault, just set the masteries / talent levels from there.)

Individual talent effective mastery should be fixed by default, but we should allow users to set it precisely - what could the UI for that look like?

We want to allow users to add a precise x.xx number (usually positive, can be negative) modifier 

## Other Concerns

Definitely consult the code for the various in-game interfaces I'm describing, as I'm interested in emulating them closely when it makes sense. Let me know anything interesting you find, or if you have ideas for improving the UI for web/mobile or in general.

If a character is loaded from the vault, we should display their name somewhere (maybe just the browser tab title, maybe on page, whatever won't waste space). Certainly on the charsheet, and clicking that name should open their vault entry in a new tab.

We should also offer an option on the charsheet / creation/import pages to refresh/reset a character to the state of the current character vault entry for that char.

Also, is there a way for us to have a very minimal amount of memory for a user's browser, allowing them to reload past characters quickly without vault lookups or twiddling knobs? It can be optional behind a checkbox, but I think it would be a nice touch. I'd like to avoid GDPR-style cookie/privacy warnings etc though, if at all possible. At the very least, remembering the te4 username and last character vault entry would be great touches.

Being able to "save" a character locally in the browser and select them again from a list would be a nice touch. Should be saved just by char name (the name itself, not the vault entry style, so "Blahblah" instead of "Blahblah the level 38 Cornac Rogue"

Would it be possible to have toggles for turning on/off content/changes from the various DLCs?

I'd like to be able to display talent information for fixedarts as well, how feasible does that seem?

I want to experiment with having a fleet of agents work on this in parallel. Are there any particular concerns or strategies of note there? How can they safely share information as they work and avoid stepping on each other's toes?

I think in general we can assume that char vault entries did not have unused points remaining in anything? Doubt there's any way to see that.

We should cache: all presets, all presets with Adept applied, all basic race/class combinations?

Trying to leave the page without changes saved to your character should pop up a dialog (the usual browser dialog or our own?) asking if you want to leave / if you want to save changes to your character or not. (Should never happen on unnamed presets, or if the user has done minimal interaction like checking the Adept checkbox only, etc. If the user makes a lot of changes to a preset for some reason, maybe we could think about a "do you want to save this character" dialog for that too, but only if a significant amount of stat tweaking happened.)

## Future Functionality

* Someday I'd like to be able to do inventory/loadout management as well, where you can wear/remove items from your inventory and load/wear fixedarts and vanilla weapons/gear.

* Beyond that, being able to generate randarts like the "Random Object" flow in dev mode would be really nice.

* Would be nice if we could estimate the stats/points remaining available to a character and actually give the exact number remaining.

* We can pull in talent description clarification notes from the wiki, as many in-game talent descriptions are incorrect. (All the wiki text is available on the dev machine in `~/code/tome-wiki-updates/talents/*/page/`, but note that many wiki pages are very outdated, so we'd need to audit the notes for accuracy/relevance.)
    * (We can also generate our own notes via analysis)

* I'd like to be able to display the race/class info like tometips does, but I'm worries about making the interface too cluttered with different tabs. Maybe a "Basic Info" tab somewhere? This can be a todo for later.

