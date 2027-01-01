# Card:<GEMP id> addresses

GEMP's **Go to Wiki Page** opens `https://swccg.com/wiki/index.php?title=Card:<id>`. Each `Card:<id>` page forwards to the
article of that card version. The wiki owns these addresses: a rename or a new version is repaired here, with no GEMP release.

Run after a batch of card articles, a page move, a change of an infobox GEMP ID, or new GEMP card ids:

```
python3 ../characteristics/dump_wk.py cards.jsonl            # repeat until DONE
python3 card_links.py --gemp <swccg-gemp checkout> --cards cards.jsonl          # check: expect "problems 0"
python3 card_links.py --gemp <swccg-gemp checkout> --cards cards.jsonl --fix    # write what is missing, dead or wrong
```

- MISSING, DEAD, BLANK, WRONG: `--fix` repairs them.
- UNDECIDED: no article claims the id. Set the id as the GEMP ID in the right article's infobox (best), or add a line to
  `overrides.tsv` with the closest version of the same card.
- TARGET GONE: an `overrides.tsv` line names an article that was moved or deleted. Correct the line.
- Cards of a part of GEMP that is not open to players yet (its file under `story/` says `"ready": false`) are left out until it opens.
- Never delete `Card:` pages in a redirect cleanup. They are addresses other sites use, not leftovers.

The same check without the wiki dump (existence only, no sign-in): `tools/wiki-links/check.mjs` in billbisco/swccg-gemp.
