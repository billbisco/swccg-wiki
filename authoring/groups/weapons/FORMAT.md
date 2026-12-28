# Card groups: shared format (weapons, devices, starships, vehicles, creatures)
Owner: weapons. Used by: weapons, ships. A "group" is a word that other cards or rules use for a kind of card ("a blaster", "any tractor beam", "a freighter").

## Names
- Hub page: `Card groups` (free on 24 Dec). Category: `Category:Card groups` (in Category:Game concepts).
- Infobox row label: `Group` for one, `Groups` for two or more, linked to the hub.
- Group page title: the word in sentence case, plain when free (`Rifle`, `Freighter`). Add ` (group)` when the title is a card or other page, or differs from one only by capitals (`Blaster (group)`, `Ion cannon (group)`). Never overwrite or redirect a card page. An existing concept page that already explains the group is reused as the link target.
- Several small groups may share one page; the link target is then `Page#Section`.

## Data line (one JSON per agent)
`<agent>/out/groups.json` = `{"<wiki page title>": [["<label>", "<link target>"], ...], ...}`
- One entry per version page (all languages), only pages with at least one group. Labels in the order to show, most specific last is NOT required: general group first (blaster, then blaster rifle, then rifle).
- Label = what the reader sees, lower case unless it is a name (`blaster`, `Ewok weapon`, `Rebel starship`, `TIE`).
- At most 8 per page.
`<agent>/out/index.json` = `{"<label>": {"page": "<link target>", "type": "Weapon|Device|Starship|Vehicle|Creature", "cards": n, "light": n, "dark": n}}` for the hub.

## Templates (weapons writes them, in weapons/out/tpl/)
- `Template:Card group row`: `{{Card group row|g1=blaster|t1=Blaster (group)|g2=rifle}}`. `t` only when the target is not simply the label with a capital first letter. `g1=none` hides the row.
- `Template:Card group/data`: picks the bucket by first letter, as Card characteristic/data does.
- `Template:Card group/data/A` ... `/Z`, `/0`: `#switch` on the page title.
- `weapons/merge_groups.py <outdir>` merges both groups.json files into the buckets and the hub, and stops if one page is in both. Agents do not write buckets themselves.
- Template:Card: one line after the characteristic row, for all types; per-page override `|group=`, `|group2=` ... `|group8=`, `|group=none`.

## Group page layout (files: `<agent>/out/pages/<Page title>.wiki`, `/` and `:` as `_`)
1. `{{Hatnote|For the card, see [[X]].}}` when a card has the name.
2. Lead: one or two sentences. "A '''blaster''' is a kind of weapon in ''[[Star Wars CCG]]''. ..." with the rule reference.
3. `== Rules ==` bullets, each with a `<ref>` holding the Preserved copy.
4. `== <Plural> ==` comment "Generated from card data by swccg-wiki authoring/groups/ ...", a count sentence, then
   `{| class="wikitable sortable card-group"` / `! Card !! Side !! Type !! Set(s) !! Notes`. One line per card family, linked to its first printing; Set(s) = first set and later Virtual versions in the group, no reprint editions; Notes = the words that give the group (title / class / icon / lore: “...” / game text: “...”).
5. Optional second table or section (for example cards with a permanent blaster).
6. `== See also ==` (hub first), `== References ==`, `<references />`, `[[Category:Card groups]]`.
Reference names and wording: weapons/refs.py (same sources and Preserved copies as the characteristic pages).

## Hub sections
weapons writes `Card groups.wiki` with `== Weapons ==` and `== Devices ==`, and a line `<!-- SHIPS SECTIONS -->`. ships writes `ships/out/hub_sections.wiki` (`== Starships ==`, `== Vehicles ==`, `== Creatures ==`, table `! Group !! Cards !! Light !! Dark !! Rule`); it may cite `<ref name="ar2023" />`, `<ref name="gl20" />` and `<ref name="glsupp" />`, which the lead defines. merge_groups.py puts it in.

## Talk
Each agent writes `<agent>/out/Talk_Card groups_<agent>.wiki`: judgment calls and differences from GEMP and Players Committee data. No private tracker names, no ticket numbers.
