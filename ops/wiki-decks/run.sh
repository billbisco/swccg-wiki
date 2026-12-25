#!/bin/sh
# Makes the GEMP deck files of the wiki's deck pages (swccg-guild/work#1797). Run by swccg-wiki-decks.timer.
# Reads the wiki through its public API, writes only to OUT and WORK. Safe to run by hand at any time.
set -e
BASE=/opt/swccg-ops/wiki-decks                         # repo/ = clone of billbisco/swccg-wiki (authoring and ops only)
DATA=/mnt/HC_Volume_107153504/wiki-decks               # work/ = page copies and report.tsv, out/ = what nginx serves
exec 9>"$DATA/lock"; flock -n 9 || { echo "already running"; exit 0; }
git -C "$BASE/repo" pull -q --ff-only || echo "no update of the program: going on with the one here"
export GEMP_FORK=/opt/gemp-swccg GEMP_UPSTREAM=/nonexistent PYTHONDONTWRITEBYTECODE=1   # the cards that Play has
exec python3 "$BASE/repo/authoring/decks/gemp_files.py" --work "$DATA/work" --out "$DATA/out" --hold-local "$DATA/hold-local.txt" \
  --images /mnt/HC_Volume_107153504/wiki_images "$@"
