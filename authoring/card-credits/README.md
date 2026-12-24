# Card Credits generator

Builds the wiki article [Card Credits](https://swccg.com/wiki/Card_Credits) (swccg-guild/work#101).

1. `python3 dump_card_fields.py cards.jsonl` (bot sign-in; read-only)
2. Get `card_labels.json` from billbisco/swccg-gemp at the commit to cite.
3. `python3 gen_card_credits.py --labels card_labels.json --cards cards.jsonl --names card_credits_names.json --pages card_credits_pages.json --commit <40 hex> --date <YYYY-MM-DD> -o Card_Credits.wiki`
4. A new printed credit line stops the run: check it on the card image, then add it to `card_credits_names.json` (`lines`, and `person_page` when the person has an article).
5. When the cited commit changes, update `preserved` in the same file with the checked Wayback timestamp of the raw file.
6. Lint, then save with `baserevid`/`basetimestamp`. Unchanged data gives byte-identical text; keep the old `--date` when nothing else changed.

Tests: `python3 -m unittest test_card_credits`
