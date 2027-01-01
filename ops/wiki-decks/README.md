# GEMP deck files for wiki deck pages, and the index for "Find decks"

Work: swccg-guild/work#1797. Every deck page of the wiki that has a complete list gets a GEMP file from here, made again each
night. The exception is a page whose uploaded file is an original (a player's own export from GEMP or an official file): there
the button and the Download link use the upload. So they do where the upload has cards that the page does not name, mostly
defensive shields. One thing is taken from the page there too: when the page links another text of the same card than the
upload has, the night's file is the uploaded deck with the page's versions, and the button, the Download link and GEMP's catalogue
use that ("Original file" leads to the upload, which stays as it is). A correction of a page so always reaches GEMP. Uploads that were made from the page are no longer used, but nothing deletes them. Nothing is uploaded to
the wiki and no deck page is edited. The same run keeps the data pages of the card pages' Decks section, and the generated infobox
data of the card pages (`authoring/infobox_daily/refresh.py`). These are the only wiki pages it writes.

| Part | Where |
|---|---|
| Program | `authoring/decks/gemp_files.py` (converter: `authoring/regen_gemp_from_wiki.py`) |
| Pages that get no file yet | `authoring/decks/gemp_files_hold.txt`, and `hold-local.txt` in the data folder on the server |
| Nightly run, 06:20 UTC | `swccg-wiki-decks.timer` -> `run.sh` |
| Files | `https://swccg.com/wikidecks/deck-<page id>.txt` |
| Which decks have one | `https://swccg.com/wikidecks/index/<page id mod 64>.json` |
| What was left out, and why a page has no file | `/mnt/HC_Volume_107153504/wiki-decks/work/report.tsv` |
| Which uploads are originals | `upload_kind` in the program: from the comments of the upload log. A new upload counts as an original unless its comment says that it was made from the page |
| Pages where an original was replaced by a file made from the page, or got the page's versions | `["name", 1]` in the index; the wiki page then links to the file's history as "Original file" |
| Index of all wiki decklists (#1779) | `authoring/decks/nightly_index.py`, format `authoring/decks/SCHEMA.md` |
| Where GEMP reads it | `replays/wiki-decks/decks.jsonl.gz` of Test and Play (`docs/find-a-deck.md` in swccg-gemp) |
| GEMP's deck catalogue, filled last, Test before Play | `run.sh`, with `tools/deck-catalog-join.py` and `DeckCatalogImport` of swccg-gemp (`docs/deck-catalogue.md` there) |
| "Decks" section of the wiki's card pages, from the same index | `authoring/decks/publish_card_decks.py`, see `authoring/decks/CARD-DECKS.md` |
| Infobox data of the card pages: species, characteristics, capacity, groups, `Card:` addresses | `authoring/infobox_daily/refresh.py`; its last output is `infobox-refresh.log` in the data folder |
| Its own copies, logs and `problems.tsv` | `/mnt/HC_Volume_107153504/wiki-decks/index/` |
| Opened by GEMP | `deckBuild.html?wikideck=deck-<page id>.txt` |
| Button and Download on the wiki page | `open-in-gemp.js`, the part of `MediaWiki:Common.js` |

By hand: `systemctl start swccg-wiki-decks`, then `journalctl -u swccg-wiki-decks -n 5`.

Install: clone only what the program needs, on the data volume (the whole `authoring` folder takes 1.6 GB):

    git clone --filter=blob:none --sparse https://github.com/billbisco/swccg-wiki.git REPO
    git -C REPO sparse-checkout set authoring/decks authoring/gemp-data authoring/characteristics authoring/capacity authoring/groups authoring/card_links authoring/infobox_daily ops/wiki-decks

`/opt/swccg-ops/wiki-decks/repo` is a link to that clone. Then copy the two unit files to
`/etc/systemd/system`, `nginx-wikidecks.conf` to `/etc/nginx/snippets/swccg-wikidecks.conf` and include it in the
swccg.com server block, `systemctl enable --now swccg-wiki-decks.timer`.

`hold-local.txt` must exist (root only, mode 600). Without it, or when it is empty, the program stops and makes nothing.

Take away: remove the include and reload nginx, disable the timer. The wiki script then finds no index and shows no button.
Without `replays/wiki-decks/decks.jsonl.gz` GEMP's "Find decks" shows its other decks only.

There is no backup of the files: they can be made again from the wiki at any time.
