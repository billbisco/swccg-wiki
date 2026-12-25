# Deck index: FORMAT (version 1, final. Field names are those of the first draft; `stage_rank` was added)

Source: every article in Category:Decklists on the wiki (event and hub pages that sit in the category are left out).
Nothing is guessed. A value the page (or the linked event / player table) does not give is `null`, a list is `[]`.

## decks.jsonl.gz: one JSON object per line, one line per deck

| field | type | meaning |
|---|---|---|
| `id` | int | MediaWiki page id. Stable when a page is renamed. Use it as the key. |
| `page` | string | exact page title. Address: `https://swccg.com/wiki/` + title with spaces as `_`, percent-encoded |
| `revid` | int | revision the record was read from |
| `players` | [{`name`, `page`}] | `name` as shown, `page` the link target or null. Usually one, more for team decks |
| `event` | {`name`, `page`} or null | tournament or league |
| `event_type` | string | `world`, `continental`, `national`, `regional`, `state`, `major`, `online`, `retro`, `local`, `strategy` (no event: a list posted on a site), `other` (rules below) |
| `date` | string or null | `YYYY-MM-DD`, `YYYY-MM` or `YYYY`: as exact as the source gives. Day the deck was played, else published |
| `date_kind` | string or null | `played` or `published` |
| `date_from` | string or null | `event page`, `player page`, `deck page`, `index page` (DeckTech, Trandosite lists), `title`, `category`. An event's date is its first day |
| `year` | int or null | the year in the event's title when it has one (2022 Jawa Cup began in November 2021), else the year of `date` |
| `format` | {`name`, `page`} or null | format article, for example `Premiere - Death Star II` |
| `side` | `"Light"`, `"Dark"` or null | |
| `side_from` | string or null | `deck info`, `text` (opening sentence), `title`; `category` and `cards` are possible but unused now |
| `stage` | string or null | `Day 2`, `Finals`, `Published lists` |
| `finish` | string or null | text as given: `1st`, `Top 8` |
| `rank` | int or null | number when the finish is one plain place. A range or `Top 8` stays null here |
| `rank_max` | int or null | worst place the finish allows: `1st` 1, `Top 8` 8, `5th-8th` 8; also filled from the stage (a deck played in the Finals: 2). Sort on this |
| `finish_from` | string or null | `deck page`, `event table`, `player table`, `event page winner`, `event page champion`, `event page runner-up` |
| `stage_rank` | int or null | place in the standings of that day (`Day 1` 14th), which is not the finish of the event |
| `starting` | {`page`, `label`} or null | starting card (objective or location) |
| `strategy` | string or null | archetype: the Strategy line when it is a short name, else the starting card's printed name |
| `title` | string or null | the player's own or published name for the deck |
| `cards` | [[`page`, `count`, `section`, `label`]] | main deck. `page` is null for a line the wiki could not link to a card; `label` is the printed text (null when same as `page`). `section` is the type heading (`Character`, `Not identified`...) |
| `outside` | [[`page`, `count`, `section`, `label`]] | cards that do not count toward the deck: Defensive Shields, Hidden Base systems... `section` is the group heading |
| `total` | int | sum of `cards` counts |
| `total_outside` | int | sum of `outside` counts |
| `complete` | bool | false when the page says only some cards are known |
| `gemp` | string or null | file name of the GEMP importable deck, for example `PEndor HD Harvilla DS 2000 Seattle.txt`; link `https://swccg.com/wiki/Special:FilePath/` + name |
| `source` | string or null | host of the first web address under Sources (else first in the page), archive.org addresses resolved to the site they copy |
| `flags` | [string] | problems, see problems.tsv: `count` (complete list whose total is not 60), `unknown-lines`, `wrong-side-card`, `side-conflict`, `no-side`, `no-format`, `no-year`, `no-player`, `partial`, `no-cards` |

`page` in `cards` / `outside` / `starting` is the wiki title after following redirects, so it equals the title of a card article.

## Links read by rule (each is listed in problems.tsv as `note:`)
- `[[Sense]]` with no set is read as the Premiere Sense of the deck's side (Bill's rule of 8 Dec 2026), not in Episode I decks.
- A dead link is read by its printed title only when one card family of that side has that title and it is not a (V) card.
- Every other link to a missing or disambiguation page stays `null` with its label, flag `unknown-lines`.

## event_type rules
Tested on the event title in this order:

| type | title has |
|---|---|
| `online` | GEMP, Online, League, Jawa Cup, Outrider Cup, Scavenger |
| `retro` | Retro, Throwback, Reset Beta, Decipher Cards Only |
| `world` | ends in World Championship |
| `major` | Match Play, Mini Worlds, Grand Prix, Grand Slam, DPC, 2K Event, Major, Showdown, Super Open, Melee, Premiere Event, PC20, Qualifier, Winter Classic, Origins, GenCon, DragonCon, MegaCon |
| `continental` | ends in Continental Championship or European Championship |
| `national` | National, Australian Championship |
| `regional` | Regional |
| `state` | ends in State Championship or Provincial Championship |
| `major` | Open, Comic-Con and other named conventions and cups |
| `local` | tournament, Pre-Release |
| `other` | anything else |

Side events of a big event keep its type; `stage` tells (`Team Tournament`, `Drops`, `Day 3 consolation`, `6 V-Card Tournament`).

## Browser files (web/)
UTF-8 JSON without spaces; serve with gzip. Built newest deck first.

| file | gzip | holds |
|---|---|---|
| `decks.json` | about 400 KB | `{v, built, fields, players, events, formats, stages, strategies, sources, sides, decks}`. `decks` is a list of arrays in the order of `fields`: id, page, [player numbers], event number, date, year, format number, side (0 Light, 1 Dark), stage number, finish text or 0, rank_max or 0, strategy number, title or 0, total, complete 0/1, has GEMP file 0/1, source number. -1 = not known. Players and events are strings; a player string is `name` or `name\|page`, an event string `name\|event_type`. Everything a list with filters needs |
| `cards.json` | about 56 KB | `{cards: [page titles], family: [number per card]}`; cards with the same family number are versions of one card |
| `with-N.json` | up to 20 KB, 64 files | which decks use a card: file N = card number modulo 64; `{card number: [gaps]}`. Add up the gaps to get positions in `decks` (first gap counts from 0) |
| `lists-N.json` | up to 30 KB, 91 files | the lists: file N = position in `decks` divided by 200, rounded down; each entry `[id, main groups, outside groups, GEMP file name or 0]`; a group is `[heading, [entries]]`; an entry is a card number (one copy), `[card number, count]`, or `["text", count]` for a line that is no known card |

A page load needs `decks.json` only (well under 2 MB), then one `with-` file for a card filter and one `lists-` file to open a deck. All files together are about 3.3 MB gzipped.

## card-stats.json.gz
One record per card article that some deck uses: `family`, `decks` and `copies` (exactly this article), `only_outside` (decks that have it only outside the 60), `years`, `same_kind_decks` (family versions that share its (V) or non-(V) status), `family_decks`, `family_copies`, `family_years`, `formats`, `event_types`, `best` [rank_max, event, year, deck page], `deck_ids`.

## Refresh
`DECKS_DIR=<work folder> CH_DATA=<card data> sh refresh.sh` reads only changed deck pages, rebuilds everything and writes nothing to the wiki.
