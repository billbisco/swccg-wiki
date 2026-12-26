#!/usr/bin/env python3
"""Decklists that link a card version which was already replaced on the day of the event. Reads only; writes a list.

  python3 version_outdated.py decks.jsonl.gz --cards wiki_cards.jsonl > links.tsv

A reprint is no successor: only errata, slips, remasters and the like count (LATE_RX), and a white-border "(Revised)" printing doesn't.
Neither is a new picture of the same card: the version in force must have other words or other printed values than the linked one.
wiki_cards.jsonl is a fresh dump from characteristics/dump_wk.py; a version it lacks, or one without a text there, is listed.
The other half of version_after_event.py, and for the same folder: that one finds versions younger than the event, this one versions
that had a successor by then. A line that links "Force Push (V)" (2014) in a deck of 2026 is found, because "Force Push (V) (PC
Errata 2024 E1 card)" is another version of the same family, title, side, type and line that is surely dated by the event's first day.

decks.jsonl.gz is the index (authoring/decks). Only formats played with the texts of the day are looked at: Open, Legacy, Classic and
the novelties. A "Premiere - ..." or other format of a certain time has texts of its own.
Columns: page id, deck page, date, linked version, version in force then, its date.
"""
import argparse, calendar, gzip, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gemp_version as gv  # noqa: E402
import version_after_event as V  # noqa: E402

DAILY = ("Open", "Open (no Episode VII)", "Legacy Open", "Classic", "Jawa Format", "Jawa", "Ewok")

# A white-border reprint of Decipher: the black-border card stayed legal with its own words
REPRINT_RX = re.compile(r"\(Revised\)$")
VALUES = ("destiny", "power", "ability", "politics", "deploy", "forfeit", "armor", "maneuver", "hyperspeed", "landspeed", "ferocity", "uniqueness")
ICONS = ("icons", "light_icons", "dark_icons")


def printed(card: dict) -> tuple | None:
    """What a card page says the card prints: its words, values and icons. None when the page has no game text."""
    words = gv.page_text(card, drop=False)
    if not words:
        return None
    plain = lambda k: gv.norm(card.get(k) or "", drop=False)  # noqa: E731
    return tuple(words), tuple(tuple(plain(k)) for k in VALUES), tuple(tuple(sorted(plain(k))) for k in ICONS)


def same_print(cards: dict, a: str, b: str) -> bool:
    pa, pb = (printed(cards[p]) if p in cards else None for p in (a, b))
    return pa is not None and pa == pb


def load_cards(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return {c["page"]: c for c in map(json.loads, f)}


def day_range(date: str) -> tuple[str, str]:
    p = date.split("-")
    if len(p) == 3:
        return date, date
    if len(p) == 2:
        return date + "-01", "%s-%02d" % (date, calendar.monthrange(int(p[0]), int(p[1]))[1])
    return date + "-01-01", date + "-12-31"


def in_force_by(cards: dict, page: str, day: str) -> bool:
    """A version announced before it took effect ("|effective=15 August 2022") counts from that day."""
    eff = gv.REF.sub("", cards.get(page, {}).get("effective") or "")
    iv = V.interval(eff) if eff else None
    return not iv or iv[0] <= day


def successor(vs: V.Versions, page: str, first_day: str, cards: dict | None = None) -> tuple[str, str] | None:
    """The version in force on that day, when it is a younger one than the linked page; None when that is not sure."""
    r = vs.rows.get(page)
    if not r or not r[4]:
        return None
    cards = cards or {}
    best = []
    for q in vs.fam.get(r[3], []):
        s = vs.rows[q]
        if q == page or not s[4] or not V.LATE_RX.search(q) or REPRINT_RX.search(q) or V.VARIANT_RX.search(q) or V.norm_title(s[0]) != V.norm_title(r[0]) or s[1] != r[1] or s[2] != r[2] or s[8] != r[8]:
            continue
        if s[5] <= first_day and s[4] > r[5] and in_force_by(cards, q, first_day):  # surely there by then, and surely younger than the linked one
            best.append((s[5], s[4], q))
    if not best:
        return None
    last = max(best)
    # "in 2022, by 12 December" and "12 December 2022": the second is the younger one. A slip and a card with the same words: the card
    same = [b for b in best if b[2] == last[2] or b[:2] == last[:2] or same_print(cards, b[2], last[2])]
    return max(same, key=lambda b: (b[2].endswith("card)"), b))[2], last[0]


def outdated(vs: V.Versions, cards: dict, page: str, first_day: str) -> tuple[str, str] | None:
    """successor(), when it prints something else than the linked version."""
    s = successor(vs, page, first_day, cards)
    return None if s and same_print(cards, page, s[0]) else s


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decks")
    ap.add_argument("--cards", required=True)
    a = ap.parse_args()
    vs, cards = V.Versions.load(), load_cards(a.cards)
    known: dict = {}
    for line in gzip.open(a.decks, "rt", encoding="utf-8"):
        d = json.loads(line)
        if not d["date"] or not d["format"] or d["format"].get("page") not in DAILY:
            continue
        first = day_range(d["date"])[0]
        for page in dict.fromkeys(c[0] for c in d["cards"] + d["outside"] if c[0]):
            key = (page, first)
            if key not in known:
                known[key] = outdated(vs, cards, page, first)
            if known[key]:
                print(d["id"], d["page"], d["date"], page, *known[key], sep="\t")
    return 0


if __name__ == "__main__":
    sys.exit(main())
