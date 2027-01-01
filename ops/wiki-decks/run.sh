#!/bin/sh
# Makes the GEMP deck files of the wiki's deck pages (swccg-guild/work#1797), then the index of all decklists that GEMP's
# "Find decks" reads (#1779). Run by swccg-wiki-decks.timer.
# Both go into GEMP's deck catalogue (docs/deck-catalogue.md in swccg-gemp).
# After that the "Decks" section of the wiki's card pages (authoring/decks/CARD-DECKS.md).
# Last, the generated infobox data of the card pages.
# Reads the wiki through its public API, writes only to DATA, the index files, the catalogue tables of Test and Play and generated pages:
# the data of the Decks section, of the infobox rows and card groups, and the Card: addresses. Safe to run by hand at any time.
set -e
BASE=/opt/swccg-ops/wiki-decks                         # repo/ = clone of billbisco/swccg-wiki (authoring and ops only)
DATA=/mnt/HC_Volume_107153504/wiki-decks               # work/ = page copies and report.tsv, out/ = what nginx serves, index/
exec 9>"$DATA/lock"; flock -n 9 || { echo "already running"; exit 0; }
old=$(cksum < "$0")
git -C "$BASE/repo" pull -q --ff-only || echo "no update of the program: going on with the one here"
# The shell goes on with the file it has opened: after an update of this script it starts again, once.
[ "$old" = "$(cksum < "$0")" ] || [ -n "$AGAIN" ] || { exec 9>&-; AGAIN=1 exec sh "$0"; }
export GEMP_FORK=/opt/gemp-swccg GEMP_UPSTREAM=/nonexistent PYTHONDONTWRITEBYTECODE=1   # the cards that Play has
rc=0; index=new
python3 "$BASE/repo/authoring/decks/gemp_files.py" --work "$DATA/work" --out "$DATA/out" --hold-local "$DATA/hold-local.txt" \
  --images /mnt/HC_Volume_107153504/wiki_images || rc=1
# GEMP Test, then Play. replays/ is kept by a deploy; GEMP notices a new file by itself.
python3 "$BASE/repo/authoring/decks/nightly_index.py" --copies "$DATA/work/decks.json.gz" --dir "$DATA/index" --hold-local "$DATA/hold-local.txt" --made "$DATA/out" \
  --install /opt/swccg-gemp-test/replays/wiki-decks/decks.jsonl.gz --install /opt/gemp-swccg/replays/wiki-decks/decks.jsonl.gz || { rc=1; index=old; }
# The deck catalogue of GEMP: the index and the deck files in one file, then only the differences into the database. Test first; Play
# only when Test took it. The importer refuses a file that would take out more than 3% of the decks.
JOIN=/opt/gemp-swccg/tools/deck-catalog-join.py
if [ $rc = 0 ] && [ -f "$JOIN" ]; then
  if python3 "$JOIN" --index "$DATA/index/decks.jsonl.gz" --page-decks "$DATA/out" --uploads /mnt/HC_Volume_107153504/wiki_images \
      --hold "$DATA/hold-local.txt" --hold "$BASE/repo/authoring/decks/gemp_files_hold.txt" "$DATA/index/deck-catalogue.jsonl.gz"; then
    for t in "gemp_swccg_app_2 /opt/swccg-gemp-test" "gemp_swccg_app_1 /opt/gemp-swccg"; do
      app=${t% *}; f=replays/wiki-decks/deck-catalogue.jsonl.gz
      cp "$DATA/index/deck-catalogue.jsonl.gz" "${t#* }/$f"
      echo "$app:"
      docker exec "$app" nice -n 15 java -Xmx512m -cp /opt/gemp-swccg/src/gemp-swccg-async/target/web.jar \
        com.gempukku.swccgo.decks.DeckCatalogImport "/opt/gemp-swccg/$f" || { rc=1; rm -f "${t#* }/$f"; break; }
      rm -f "${t#* }/$f"
    done
  else rc=1; fi
fi
# The Decks section of the card pages: a failure here changes nothing above and goes to the phone, as the other daily checks do.
if [ $index = new ]; then
  timeout 45m python3 "$BASE/repo/authoring/decks/publish_card_decks.py" --dir "$DATA/index" --state "$DATA/card-decks.json" --gemp /opt/gemp-swccg \
    > "$DATA/card-decks.log" 2>&1 || { rc=1; tail -c 3000 "$DATA/card-decks.log" | /usr/local/sbin/swccg-ntfy-send "Wiki daily check: Decks section of the card pages" || true; }
  cat "$DATA/card-decks.log"
fi
# The infobox data of the card articles (authoring/infobox_daily/refresh.py): new and corrected card pages get theirs here, before the daily check of
# 13:20 UTC looks. About 12 minutes. A failure goes to the phone.
git -C "$BASE/repo" sparse-checkout add /authoring/infobox_daily/ /authoring/capacity/ /authoring/groups/ /authoring/card_links/ || true
timeout 50m python3 "$BASE/repo/authoring/infobox_daily/refresh.py" --gemp /opt/gemp-swccg > "$DATA/infobox-refresh.log" 2>&1 \
  || { rc=1; tail -c 3000 "$DATA/infobox-refresh.log" | /usr/local/sbin/swccg-ntfy-send "Wiki nightly job: infobox data" || true; }
cat "$DATA/infobox-refresh.log"
# Once a week: which decks are missing from the page of their player (authoring/decks/PLAYER-DECKS.md). Only a list; nothing is written to the wiki.
MISSING="$DATA/player-decks-missing.tsv"
if [ $index = new ] && [ -z "$(find "$MISSING" -mtime -6 2>/dev/null)" ]; then
  if timeout 15m python3 "$BASE/repo/authoring/decks/player_decks.py" --index "$DATA/index/decks.jsonl.gz" --hold-local "$DATA/hold-local.txt" --list "$MISSING"; then
    n=$(wc -l < "$MISSING")
    [ "$n" -le 5 ] || echo "$n decks are missing from the page of their player. The list: $MISSING" | /usr/local/sbin/swccg-ntfy-send "Wiki weekly check: player pages" || true
  else rc=1; fi
fi
exit $rc
