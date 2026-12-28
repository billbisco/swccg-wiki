# Decks that are missing from a player's page

The results tables of the player pages are ordinary text. A batch of new decks adds its own rows, and nothing looked at the pages
afterwards: on 26 December 2026, 234 decks of 65 players were not on the page of the player.

`player_decks.py` compares the nightly index of all decklists (`SCHEMA.md`) with the player pages. For each deck that the page does not link it makes

- a link in the empty Dark or Light cell, when the row of that event and round is there;
- otherwise a new row, by date, the later round of an event first.

The date, the round and the format are the ones that the pages of the other players of the event have. The words of the link come from the
event page. The Finish cell stays empty.

It never takes anything out. Where a table is not as usual, two rows fit, or a deck stands in the column of the other side, it changes
nothing and names the deck for somebody to do by hand. So it does with decks without an event. One thing it adds to a row
that is there: "(Top 8)" and the like, when that row names no round and a second row of the event goes next to it.

    python3 player_decks.py --index D/index/decks.jsonl.gz --hold-local D/hold-local.txt                  # what is missing
    python3 player_decks.py --index D/index/decks.jsonl.gz --hold-local D/hold-local.txt --out NEW        # and the new text of the pages

It writes nothing to the wiki. The hold list is the one of the deck files, kept on the server; without it the program stops.

Once a week the nightly deck job (`ops/wiki-decks/run.sh`) runs it and writes the missing decks to `player-decks-missing.tsv` in its data
folder: player, tab, deck page. With more than 5 a line goes to the phone. Nothing is filled in by that job: after a new batch of decks
somebody runs the program, looks at the pages and saves them.

## Places

`player_finishes.py` fills empty Finish cells with the place that the event page states. A number or a range in a column called Finish or Place counts. A column
called "Day 1" counts only when the text above the table says that these are the standings. On many event pages it only numbers the published
list: the Top 8 first, then everyone by the alphabet. A cell that holds something is never changed.

    python3 player_finishes.py --index D/index/decks.jsonl.gz --hold-local D/hold-local.txt --out NEW

Tests: `python3 test_player_decks.py`, `python3 test_player_finishes.py`.
