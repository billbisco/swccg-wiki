#!/usr/bin/env python3
"""Decklists that name a card which did not exist on the day of the event. Reads only; writes a list.

  python3 version_too_new.py decks.jsonl.gz > too-new.tsv

The other half of version_outdated.py. Two kinds of findings:
  later        the linked version was surely first released after the last day of the event. A set that was played earlier, at a
               pre-release or as a preview, counts from that day (version-dates.json).
               The event's last day is the later one of the index and the event page (event-dates-all.json).
  not-a-shield a card under the starting Effect whose linked version is no Defensive Shield, though that title has one. The
               title is right and the version is wrong: "Crossfire (V)", an Effect of 2009, stood for the Defensive Shield
               "Crossfire" in decks of 2015, and GEMP took the shield of 2021 for it.
               Not listed, because the deck can be right: a card whose title never was a shield, and, before 16 November 2016, a
               card without (V) or one whose title had no shield yet. Until that day the starting Effects took any cards from
               outside the deck ("with up to 10 cards", 2001; 12 in 2008; 15 in 2013), and players filled up with other cards. The two
               exceptions are Thrown Back (V) and Drop! (V) of Virtual Set 8 ("with 12 Defensive Shields"): there a card without (V) is
               listed too when a shield of its title was already there. In 2008
               Anger, Fear, Aggression (V) even played The Professor (V) of Virtual Set 9, an Effect, from there. A sheet that names
               "Chasm" and not "Chasm (V)" means the Decipher card.
Findings that somebody looked at and that are right, or can't be settled, are in version-too-new-known.tsv (deck page, linked version,
reason) and are left out; --all lists them too.
decks.jsonl.gz is the index (authoring/decks). A date without a day allows the whole month or year. A version without a date is not
listed. A finding is a question, not an error: look at the deck's source before a link is changed.
Columns: kind, page id, deck page, date, format, linked version, its first day, a version of that title from before (or empty).
"""
import argparse, gzip, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import version_after_event as V  # noqa: E402
from version_outdated import day_range  # noqa: E402

SHIELD = "Defensive Shield"
UNDER_START = "Under the Starting Effect"
ONLY_SHIELDS = "2016-11-16"   # from this day the starting Effects take Defensive Shields only (errata of both (V) cards)
# the starting Effects of 2004 to 2008 that say "with 12 Defensive Shields"
TWELVE_SHIELDS = ("Thrown Back (V) (Virtual Set 8", "Drop! (V) (Virtual Set 8")
KNOWN = Path(__file__).resolve().parent / "version-too-new-known.tsv"


def first_day(row: list) -> str | None:
    """The first day on which a version may have been played."""
    days = [d for d in (row[4], row[10] if len(row) > 10 else None) if d]
    return min(days) if row[4] else None


def last_day(deck: dict, events: dict) -> str:
    """The last day of the deck's event: a league or a cup can go on for months after the day that the index has."""
    span = events.get((deck.get("event") or {}).get("page") or "")
    day = day_range(deck["date"])[1]
    return max(day, span[1]) if span and span[0] <= day else day


def same_title(a: list, b: list) -> bool:
    return a[1] == b[1] and V.norm_title(a[0].removesuffix("(V)")) == V.norm_title(b[0].removesuffix("(V)"))


def earlier(vs: V.Versions, page: str, last: str, shield: bool = False) -> str:
    """The youngest version of the same title, (V) or not, and side that was surely there; "" when there is none."""
    r = vs.rows[page]
    found = [(s[5], q) for q, s in vs.rows.items() if q != page and s[4] and s[5] <= last and (not shield or s[2] == SHIELD)
             and same_title(r, s) and not V.VARIANT_RX.search(q)]
    return max(found)[1] if found else ""


def has_shield(vs: V.Versions, page: str) -> bool:
    return any(s[2] == SHIELD and same_title(vs.rows[page], s) for s in vs.rows.values())


def may_lie_there(row: list, last: str, shield: str, deck: dict) -> bool:
    """A card that is no shield could be put under the starting Effect of that time."""
    if shield and any(c[0] and c[0].startswith(TWELVE_SHIELDS) for c in deck["cards"]):
        return False
    return last < ONLY_SHIELDS and not (shield and row[0].endswith("(V)"))


def known(path: Path = KNOWN) -> set[tuple[str, str]]:
    return {tuple(line.split("\t")[:2]) for line in path.read_text("utf-8").splitlines() if line and not line.startswith("#")}


def findings(vs: V.Versions, deck: dict, events: dict) -> list[tuple[str, str, str, str]]:
    """[(kind, page, first day, earlier version)] of a deck of the index."""
    if not deck["date"]:
        return []
    last = last_day(deck, events)
    out = {}
    for card in deck["cards"] + deck["outside"]:
        row = vs.rows.get(card[0]) if card[0] else None
        day = first_day(row) if row else None
        if day and day > last:
            out[card[0]] = ("later", card[0], day, earlier(vs, card[0], last))
    for card in deck["outside"]:
        row = vs.rows.get(card[0]) if card[0] else None
        if row and card[2] == UNDER_START and row[2] != SHIELD and card[0] not in out and has_shield(vs, card[0]):
            before = earlier(vs, card[0], last, shield=True)
            if not may_lie_there(row, last, before, deck):
                out[card[0]] = ("not-a-shield", card[0], first_day(row) or "", before)
    return list(out.values())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decks")
    ap.add_argument("--all", action="store_true", help="with the findings of version-too-new-known.tsv")
    args = ap.parse_args()
    vs, skip = V.Versions.load(), set() if args.all else known()
    with gzip.open(args.decks, "rt", encoding="utf-8") as f:
        for deck in map(json.loads, f):
            for kind, page, day, before in findings(vs, deck, V.event_dates()):
                if (deck["page"], page) in skip:
                    continue
                print(kind, deck["id"], deck["page"], deck["date"], (deck["format"] or {}).get("page") or "", page, day, before, sep="\t")
    return 0


if __name__ == "__main__":
    sys.exit(main())
