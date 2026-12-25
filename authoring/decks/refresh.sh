#!/bin/sh
# One command: reads the wiki (about 5 minutes, 150 requests, 1 a second) and rebuilds every file. Writes nothing to the wiki.
# CH_DATA: folder with a fresh wiki_cards.jsonl (../characteristics/dump_wk.py) and famorder.json (fetch.py). DECKS_DIR: work folder;
# the first time run src/fetch.py there, which reads all 18,000 deck pages.
set -e
: "${DECKS_DIR:?}" "${CH_DATA:?}"; mkdir -p "$DECKS_DIR/work" "$DECKS_DIR/block" "$DECKS_DIR/web"
cd "$(dirname "$0")/src"
python3 fetch_delta.py
python3 parse.py
python3 joinfetch.py
python3 build.py > "$DECKS_DIR"/work/build.log
python3 cards.py > "$DECKS_DIR"/work/cards.log
python3 block.py > "$DECKS_DIR"/work/block.log
python3 web.py > "$DECKS_DIR"/work/web.log
python3 verify_counts.py
head -2 "$DECKS_DIR"/work/build.log "$DECKS_DIR"/work/block.log "$DECKS_DIR"/work/web.log
