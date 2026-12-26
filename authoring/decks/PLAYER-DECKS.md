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

    python3 player_decks.py --index D/index/decks.jsonl.gz --hold FILE              # what is missing
    python3 player_decks.py --index D/index/decks.jsonl.gz --hold FILE --out NEW    # and the new text of the pages

It writes nothing to the wiki. `--hold` is a list of player pages that stay as they are, one a line. It is not in this repository; without it, or
when it is empty, the program stops. Test: `python3 test_player_decks.py`.
