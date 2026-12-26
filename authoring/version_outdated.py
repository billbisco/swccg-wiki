#!/usr/bin/env python3
"""Decklists that link a card version which was already replaced on the day of the event. Reads only; writes a list.

  python3 version_outdated.py decks.jsonl.gz [--formats open,jawa] > links.tsv

A reprint is no successor: only errata, slips, remasters and the like count (LATE_RX). Two versions can still have the same words.
The other half of version_after_event.py, and for the same folder: that one finds versions younger than the event, this one versions
that had a successor by then. A line that links "Force Push (V)" (2014) in a deck of 2026 is found, because "Force Push (V) (PC
Errata 2024 E1 card)" is another version of the same family, title, side, type and line that is surely dated by the event's first day.

decks.jsonl.gz is the index (authoring/decks). Only formats played with the texts of the day are looked at: Open, Legacy, Classic and
the novelties. A "Premiere - ..." or other format of a certain time has texts of its own.
Columns: page id, deck page, date, linked version, version in force then, its date.
"""
import calendar, gzip, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import version_after_event as V  # noqa: E402

DAILY = ("Open", "Open (no Episode VII)", "Legacy Open", "Classic", "Jawa Format", "Jawa", "Ewok")


def day_range(date: str) -> tuple[str, str]:
    p = date.split("-")
    if len(p) == 3:
        return date, date
    if len(p) == 2:
        return date + "-01", "%s-%02d" % (date, calendar.monthrange(int(p[0]), int(p[1]))[1])
    return date + "-01-01", date + "-12-31"


def successor(vs: V.Versions, page: str, first_day: str) -> tuple[str, str] | None:
    """The version in force on that day, when it is a younger one than the linked page; None when that is not sure."""
    r = vs.rows.get(page)
    if not r or not r[4]:
        return None
    best = []
    for q in vs.fam.get(r[3], []):
        s = vs.rows[q]
        if q == page or not s[4] or not V.LATE_RX.search(q) or V.VARIANT_RX.search(q) or V.norm_title(s[0]) != V.norm_title(r[0]) or s[1] != r[1] or s[2] != r[2] or s[8] != r[8]:
            continue
        if s[5] <= first_day and s[4] > r[5]:  # surely there by then, and surely younger than the linked one
            best.append((s[5], q))
    best.sort()
    # Two of the same day (the card and its slip) say the same: the card
    top = [q for d, q in best if best and d == best[-1][0]]
    return (next((q for q in top if q.endswith("card)")), top[0]), best[-1][0]) if top else None


def main() -> int:
    vs = V.Versions.load()
    known: dict = {}
    for line in gzip.open(sys.argv[1], "rt", encoding="utf-8"):
        d = json.loads(line)
        if not d["date"] or not d["format"] or d["format"].get("page") not in DAILY:
            continue
        first = day_range(d["date"])[0]
        for page in dict.fromkeys(c[0] for c in d["cards"] + d["outside"] if c[0]):
            key = (page, first)
            if key not in known:
                known[key] = successor(vs, page, first)
            if known[key]:
                print(d["id"], d["page"], d["date"], page, *known[key], sep="\t")
    return 0


if __name__ == "__main__":
    sys.exit(main())
