# decklist_logic: logic audit of transcribed decklists (swccg-guild/work#1545)

Flags lines on scan-transcribed decklists (pages with `== Scan ==`) that cannot be right: cards whose own text needs
a card the deck lacks (REQ-DEPLOY: Open Fire! without an AAT), two objectives, duplicate unique locations or shields,
names that are no card title, rare look-alike titles, cards printed after the event or outside its pool. Each flag
quotes the card text or field it relies on. Other-side cards that the deck's objective (or another card) deploys are
not flagged. Same flag on 4+ decks becomes a `-PATTERN` row (card data, not the sheet).

    python3 cards.py dests.json cards.json            # card infobox data for the link targets (wiki API)
    python3 check.py --decks decks.json --cards cards.json --universe cards.jsonl --events event_dates.json --out flags.tsv
    python3 -m pytest -q

Re-check procedure for flags: HOWTO.md in the #1545 evidence (PC `~/.grok/claude-agent/1545-work/HOWTO.md`).

In decklist_lint.py (AC3): `python3 decklist_lint.py PAGE.wiki --title T --logic cards.json [--logic-universe cards.jsonl]
[--logic-events event_dates.json]` adds `LOGIC-<RULE>` warnings for transcribed pages (no network; NEAR-MISS, OTHER-SIDE and
VERSION-AFTER-EVENT are left to the batch run / lint's own checks). Off unless `--logic` is given.

Data notes (8 Dec 2026): a card text that lets another kind stand in ('"T-47" on [Hoth] weapons may be treated as "AT-RT"')
satisfies REQ-DEPLOY; a later-release card whose own date is on or before the event counts as in the pool (V9.1 Preview Set
cards at the 2013 World Championship).
