# Remastered cards on the card pages

Shows our CardMaker picture of a card on the card's own page: the remastered card is the first picture, the published
slip stays below it, the info box gets one line, and the section "Remastered card" shows the pictures side by side,
where the words come from and what we added. Layout: `SWCCG Wiki:Samples/Remastered card`. No list of our own versions.

- `cards.jsonl`: one line per page. `remaster` (our picture, then its back), `published` (picture and label, the slip
  first), `words`, `card` (the Decipher card under it), and only where needed `added`, `differs` (a corrected printing
  mistake, with its `<ref>`), `note` (line under the published picture), `add` (published pictures that the page lacks).
- `paint`: `ok` when the remaster was compared with its slip and has the same paint, `wrong` when it has not. Without `ok`
  the page waits. `--done FILE` names live pictures that were compared and are right, one
  per line, corrected ones too: their pages become ready.
- `buttons`: the page has the Original / Remastered buttons. Add `--buttons` to save these too: the
  `chrome/card-image-viewer.js` that opens on the remastered card is live since 1 January 2027.
- `lead`: `published` when the page already shows a whole card published by the Players Committee: it stays the first picture,
  and the page only gets the section.
- `hand`: why a page needs a person first. The tool leaves it alone.
- `templates/`: the repeated words. Change them there, run `remastered_cards.py templates`, and every page follows.

```
export PYTHONPATH=<ai-team-skills>/shared/swccg-wiki-core-rules/scripts:<ai-team-skills>/shared/swccg-wiki/scripts
python3 remastered_cards.py list  --wrong wrong-paint.txt --done wrong-paint-done.txt
python3 remastered_cards.py check --limit 20
python3 remastered_cards.py save  --limit 20
# the pages that waited for their picture
python3 remastered_cards.py save --buttons --wrong wrong-paint.txt --done wrong-paint-done.txt
```

`save` reads each page right before it saves it, changes only the pictures, the caption, the Remastered line and the
section, and stops at a page that is not what the entry was made for (another caption, a cropped picture, a published
picture that is missing). Run it twice: the second run says SAME. A corrected picture under the same file name needs no
run at all.

The Original / Remastered buttons (`chrome/card-image-viewer.js`) stay. On a page that leads with the remastered card
they open on it and stand right under it. Known limit: a signed-in reader who saved "Original" also gets the remastered
card first there, because the stored account value is the same as the unset one. A guest's saved choice is kept.
