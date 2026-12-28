# The "Decks" section of the card pages

Work: swccg-guild/work#1779. After Rulings, a card page says how many decklists name this version of the card, from which years, and lists up
to five of them. A link leads to all decks with any version of the card in GEMP's "Find decks". A version that no list names gets one line
and that link when another version of the card is played; a card that nobody played has no section.

| Part | Where |
|---|---|
| The line in `Template:Card`, before "Pulled by" | `{{#ifeq:{{{decks\|}}}\|none\|\|{{Card decks/data/{{#expr:{{PAGEID}} mod 512}}}}}}` |
| Layout and words | `Template:Card decks`. The text in `src/card_decks.py` is the first version; the program never writes over the wiki's |
| Numbers and decks | `Template:Card decks/data/0` to `/511`, one row per card page, by page number |
| What the rows say, and what counts as a noticeable change | `src/card_decks.py`; which five decks: `src/block.py`; GEMP's title of a card: `src/gtitle.py` |
| The job | `publish_card_decks.py`, last step of `ops/wiki-decks/run.sh` (06:20 UTC); saves with `save_card_decks.php` |
| Its dates | `/mnt/HC_Volume_107153504/wiki-decks/card-decks.json`; its last output is `card-decks.log` beside it |

Why 512 pages: a change of one data page makes the wiki rebuild the card pages that use it, about 29. One data page for all would rebuild all 14,800.

## Two cards with one title

28 titles belong to two different cards of one side (Alter of Premiere and of Coruscant). GEMP's "Find decks" calls them "Alter (Premiere)" and
"Alter (Coruscant)", and the link of a card page names the one. The list is `same-title-cards.json` in swccg-gemp, written from the wiki's version table:

    DECKS_DIR=index CH_DATA=index/cards python3 src/same_title.py --gemp /path/to/swccg-gemp

Run it when `SameTitlesTests` of swccg-gemp names a card that is missing, and commit the file there. `gtitle.py` reads it from the GEMP folder that the job is given.

## When it writes

- Every night: only the data pages that name a deck which was renamed, deleted or put on hold.
- Every 7 days: also those with a noticeable change: other decks or years, a new or lost row, a number that moved by more than a tenth (any
  change up to 5).
- Every 91 days: every page that differs.

More than 300 pages outside the 91-day run: the weekly update is not made, only the corrections of the night, and a message goes to the
phone. So it does when a page could not be saved or reads differently afterwards. The rest of the nightly deck job is not touched by that.
A page somebody edited while the job ran is left alone and tried again on the next run. Saves are bot edits kept out of Recent Changes,
reviewed at once. The backup skips the data pages (`ops/VERSION-BACKUPS.md`), because this job can make them again.

## By hand, on the server

    cd /opt/swccg-ops/wiki-decks/repo/authoring/decks; D=/mnt/HC_Volume_107153504/wiki-decks
    python3 publish_card_decks.py --dir $D/index --state $D/card-decks.json --gemp /opt/gemp-swccg --dry              # what would be written
    python3 publish_card_decks.py --dir $D/index --state $D/card-decks.json --gemp /opt/gemp-swccg --mode weekly --limit 512

`--start` writes all pages for the first time and makes the file with the dates. Without that file the job does nothing.
Tests: `python3 src/test_card_decks.py`, `python3 test_publish_card_decks.py`.

## The way back

- No section on one card: `|decks=none` in its `{{Card}}`.
- No section anywhere: take the line out of `Template:Card` (undo that edit). The wiki rebuilds all card pages within about an hour. The
  data pages can stay.
- Stop the job only: move `card-decks.json` away. The section stays as it is.
