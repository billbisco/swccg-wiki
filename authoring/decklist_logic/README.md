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
