# sheet_traps: a saved reading of a deck sheet against the wiki page

Comparing the names of a reading with the names on a page misses some mistakes, because a short name and the wrong
card look alike. These checks list the places to look at again. A flag says that sheet reading and page differ, not
which one is right: open the scan before changing a page.

| Rule | What it finds | Example |
|---|---|---|
| `COMBO` | a combination card on one side, only one of its halves on the other; a link label that names a half of the combination card it leads to | "Masterful Move" and Masterful Move & Endor Occupation |
| `OWN-NAME` | the reading is the exact title of a card that existed at the event, the page has another card | "Vader (V)" with Darth Vader (V); "Motti (V)" with Admiral Motti (V) |
| `SHARED-NAME` | a nickname that fits several cards | "Jedi Knight" |
| `V-COUNT` | another number of (V) copies than on the sheet, for a title with both versions | one ticked line and two ditto marks |
| `NOT-A-CARD` | a decklist link to a page that is no card, or to a disambiguation page | Tatooine |

An empty (V) box beside a **ditto mark** repeats the line above, because most players tick only the first copy
(`resolve_dittos`). For a player who ticks more dittos than they leave empty, it means the card without (V). A second
copy that is written out in full without a tick is always the card without (V).

    python3 check.py --cards cards.json --pages pages.json --readings readings.json --alias alias.json \
        --retitled retitled.json --dates dates.json > flags.tsv
    python3 -m pytest -q

| File | Format |
|---|---|
| `cards.json` | `[{"page", "title", "side", "type", "released", "virtual"}]`, one row per card page (the version table) |
| `pages.json` | `{deck page: wikitext}` |
| `readings.json` | `{deck page: [[name, (V) ticked, ditto mark]]}`; without the third value the dittos count as resolved |
| `alias.json` | `{nickname: card title}`; never used for a nickname that is a card title of its own |
| `retitled.json` | `{old title: new title}` for cards that were given another title |
| `dates.json` | `{deck page: event date}`; a card released later does not count |

Expected flags, not errors: "He Is Not Ready & Imperial Propaganda" for He Is Not Ready (V) from 2013 on (the card was
given that title), and readings that already write a likely full name for a short word on the sheet.
