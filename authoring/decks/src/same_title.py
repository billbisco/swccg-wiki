"""Titles that two different cards of one side have, for GEMP's "Find decks" (swccg-guild/work#1851). The finder knows cards by title; the wiki's
version table knows which pages are versions of one card.

  DECKS_DIR=index CH_DATA=index/cards python3 same_title.py --gemp /path/to/swccg-gemp

Writes src/gemp-swccg-server/src/main/resources/same-title-cards.json there. Run it when GEMP's SameTitlesTests names a card that is missing.
Only titles of which two cards are in decks are in it: a card of Reflections Gold that nobody played changes nothing for the card that everybody plays.
"""
import argparse, collections, json, re, sys
from pathlib import Path
import gtitle
from cards import CARD, FM

# Pages that the version table has apart though they are the same card
ONE_CARD = {"Hoth (Revised)": "Hoth (Light)"}
# Printed as "The Mandalorian" in 2009; GEMP has it under the title of today
UNDER_ANOTHER_TITLE = {"The Mandalorian": "Jango Fett (Virtual Block 5)"}


def gemp_id(text):
    """"1_71o", "1_71*", "213_49o1" -> "1_71", "1_71", "213_49\""""
    m = re.match(r"(\d+_\d+)", text or "")
    return m and m[1]


def label(pages):
    """The set of the first printing: "Premiere", "Virtual Set 16" """
    # The First Anthology had a few cards months before their own set
    first = min(pages, key=lambda p: (CARD[p]["set"] == "First Anthology", released(CARD[p]), len(p), p))
    return re.sub(r" (?:Limited|Unlimited)$", "", CARD[first]["set"].split(":")[0])


def released(card):
    y = re.search(r"\b(?:19|20)\d\d\b", card.get("released") or ""); month = 0
    for i, m in enumerate("January February March April May June July August September October November December".split(), 1):
        if m in (card.get("released") or ""):
            month = i; break
    return int(y[0]) if y else 9999, month


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--gemp", required=True, type=Path); a = ap.parse_args()
    titles = gtitle.titles(a.gemp, names=False)
    families = collections.defaultdict(lambda: collections.defaultdict(list))
    for page, card in CARD.items():
        t = gtitle.gemp_title(page, card.get("side"), titles)
        if t and card.get("side") in ("Light", "Dark"):
            families[t, card["side"]][CARD[ONE_CARD.get(page, page)]["fam"]].append(page)
    # GEMP's other numbers for one card: 1271_21 is 601_195
    numbers = collections.defaultdict(set)
    for l in (a.gemp / "src/gemp-swccg-cards/src/main/resources/blueprintMapping.txt").read_text(encoding="utf-8").splitlines():
        pair = [gemp_id(x.strip()) for x in l.split("#")[0].split(",")]
        if len(pair) == 2 and all(pair):
            for one in pair:
                numbers[one] |= set(pair)
    out = []
    for (title, side), cards in sorted(families.items()):
        if sum(1 for f in cards if f in FM and FM[f]["decks"]) < 2:
            continue
        names = {f: "%s (%s)" % (title, label(p)) for f, p in cards.items()}
        if len(set(names.values())) < len(names):
            sys.exit("two cards would be called the same: %s" % names)
        for f, pages in sorted(cards.items(), key=lambda z: names[z[0]]):
            pages += [p for p, other in UNDER_ANOTHER_TITLE.items() if other in pages]
            ids = {gemp_id(CARD[p].get(k)) for p in pages for k in ("gemp_id", "card_uid")} - {None}
            for one in list(ids):
                ids |= numbers[one]
            out.append(dict(title=title, side=side.upper(), name=names[f], ids=sorted(ids, key=lambda i: tuple(map(int, i.split("_")))), pages=sorted(pages)))
    target = a.gemp / "src/gemp-swccg-server/src/main/resources/same-title-cards.json"
    target.write_text("[\n" + ",\n".join(json.dumps(o, ensure_ascii=False) for o in out) + "\n]\n", encoding="utf-8")
    print("%d titles, %d cards -> %s" % (len({(o["title"], o["side"]) for o in out}), len(out), target))


if __name__ == "__main__":
    main()
