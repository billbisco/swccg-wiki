# #1487 migration dry run: 40 sample pages

Tool: `swccg-wiki/authoring/decklist_outside_migrate.py --batch samples-before.json --outdir migration-dryrun --online` (read-only; commit 00cf1614aa).

Pages: 40; changed: 36; unchanged: 4 (1996 Asselin and 2014 Sokol have no outside cards; 2018 Jordi Paul has none listed; 2021 Retro PDS2 Joe Olson's shield block is needed to make 60, so it is left and flagged).

| Change / flag | Lines | Pages |
|---|---|---|
| moved group: Defensive Shield | 23 | 23 |
| non-shield reclassified → under_se | 49 | 18 |
| relinked shield link (same-name non-shield page → shield page) | 76 | 17 |
| moved group: Defensive Shields | 9 | 9 |
| non-shield reclassified → other / Jabba's Prize (V) | 7 | 7 |
| (V) shield link left as is (version depends on era) | 15 | 5 |
| case 4 moved out of the Deck part (scan-proven) → under_se | 3 | 2 |
| moved group: Additional cards | 2 | 2 |
| moved group: Defensive shield | 2 | 2 |
| moved group: Outside deck (characters) | 2 | 2 |
| case 4 moved out of the Deck part (scan-proven) → other | 1 | 1 |
| moved group: Defensive Shields [level-2 section] | 1 | 1 |
| moved group: Outside deck (Defensive Shields) | 1 | 1 |
| moved group: Outside deck (starships) | 1 | 1 |
| moved group: Outside deck (systems under Hidden Base) | 1 | 1 |
| non-shield reclassified → other / Dreadnaught-Class Heavy Cruiser (outside the game) | 1 | 1 |
| non-shield reclassified → other / Hidden Base systems | 6 | 1 |
| non-shield reclassified → other / Imperial Pilot (outside the game) | 1 | 1 |
| FLAG left as is | 1 | 1 |
| FLAG shields may be in the 60 | 1 | 1 |
| FLAG unclear | 1 | 1 |

## Deck part before → after (pages where it changed or isn't 60)

- 2007 Dantooine Regionals Matthew Ortiz DS Imperial Occupation (V): 62 → 60
- 2007 Maryland State Championship Mike Battaglia DS Agents Of Black Sun: 63 → 63
- 2008 Worlds Day 2 Jim Li DS Agents Of Black Sun: 59 → 59
- 2008 Worlds Day 2 Rick Zuchowski DS This Deal Is Getting Worse All The Time: 64 → 64
- 2009 Match Play Championship Day 1 Casey Anis LS We'll Handle This: 62 → 60
- 2009 Match Play Championship Day 1 Tom Schwarz DS Ralltiir Operations: 63 → 60
- 2012 Worlds Day 2 Don Price DS Endor Operations: 59 → 59
- 2014 Philadelphia Premiere Anthony Natale DS Hunt Down and Destroy the Jedi: 67 → 67
- 2014 Philadelphia Premiere Wayne Cullen DS Set Your Course For Alderaan: 66 → 66
- 2014 Worlds Day 2 Casey Anis LS Hidden Base: 63 → 63
- 2014 Worlds Day 2 Kyle McLean LS Watch Your Step: 63 → 63
- 2018 European MPC Results Jordi Paul DS Bring Him Before Me: 61 → 61
- 2021 Retro PDS2 Top 8 Joe Olson DS ISB Operations: 55 → 55

Pages still not 60 are source/transcription problems the tool does not guess at (the lint reports them).

## Flags (need a human)

- **2009 Match Play Championship Day 1 Casey Anis LS We'll Handle This**: unclear: What're You Tryin' To Push On Us? outside the deck; the Starting Effect in force took Defensive Shields only [What're You Tryin' To Push On Us?]
- **2014 Worlds Day 2 Casey Anis LS Hidden Base**: left as is: 'Hidden Fortress' box holds non-system cards (needs scan check)
- **2021 Retro PDS2 Top 8 Joe Olson DS ISB Operations**: shields may be in the 60: deck part 55 + shield block 5 = 60; left as is

## Talk-note suggestions

- **2009 Match Play Championship Day 1 Casey Anis LS We'll Handle This**: What're You Tryin' To Push On Us?: the scan lists it in the Defensive Shields box, but the Starting Effect in force took shields only; kept outside the deck as on the sheet.
- **2014 Worlds Day 2 Casey Anis LS Hidden Base**: The Hidden Fortress group lists cards that are not systems; kept as on the sheet.

Files: `<page>.diff` (unified diff) and `<page>.new.wiki` (full new text) per changed page; `report.json` has every change and flag; `samples-before.json` is the input.
## Talk-note suggestions

- **2014 Worlds Day 2 Casey Anis LS Hidden Base**: The Hidden Fortress group lists cards that are not systems; kept as on the sheet.

Files: `<page>.diff` (unified diff) and `<page>.new.wiki` (full new text) per changed page; `report.json` has every change and flag.

## All 445 "case 4" pages from the survey (`case4-status.tsv`)

The survey's case-4 list (270 strong + 175 possible: under-effect cards in the main sections) was run through the tool (read-only):
- 136 pages: scan transcription proves the cards were in the sheet's Defensive Shields box, so the tool moves them out of the Deck part (100 Under the Starting Effect; 36 under Other cards outside the deck with a Talk note, because the deck's Starting Effect was Drop! (V) / Thrown Back (V), whose text took Defensive Shields only; 32 of these are 2009).
- 45 pages: **needs scan check** (no scan transcription for that page, or it doesn't show the cards in the box); left as is.
- 264 pages: the cards don't account for the excess exactly (or pre-2001 noise); left as is.
