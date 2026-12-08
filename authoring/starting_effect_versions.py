"""Starting Effects whose limit of cards under them changed by errata (swccg-guild/work#1526).

A decklist links the version in force on its event date: the latest version dated on or before the event. Dates come from
each version page and its sources (Template:Card errata/<family> column dates):
  Knowledge And Defense (V) / Anger, Fear, Aggression (V), Virtual Legacy (Virtual Block 4):
    Original  - Virtual Block 4 release sheet, official text as of 7 December 2009: "up to 12 cards"
    PC-E1     - PC Virtual Cards Master List, official text as of 27 April 2013: "up to 15 cards". In tournament use by
                6 April 2013 (swccg-guild/work#1542: PC forum t=49082, the TD of that day's Grand Series event ruled 15
                "8.3 legal"; 32 of the 39 Day 1 decklists of the 2013 Texas Mini Worlds, 19-21 April 2013, put 15 under
                it). The announcement itself is not archived; the version page has |released=by 6 April 2013.
Checked and unchanged (no limit change, so not listed): He's No Jedi, Jabba, This Is Your Last Chance! (5 cards in every
version), Ineffective Maneuver (V) / Sudden Impact (V) (5 cards; "up to 5" -> "with 5" in 2006, same limit), Virtual Set 15
K&D / AFA (12 cards, one version).
"""
from __future__ import annotations

import re

# family -> [(version date ISO or "" for the first version, page title, limit)], oldest first
FAMILIES = {
    "Knowledge And Defense (V)": [
        ("", "Knowledge And Defense (V) (Virtual Block 4)", 12),
        ("2013-04-06", "Knowledge And Defense (V) (Virtual Block 4) (PC Errata 2013 Master List slip)", 15),
    ],
    "Anger, Fear, Aggression (V)": [
        ("", "Anger, Fear, Aggression (V) (Virtual Block 4)", 12),
        ("2013-04-06", "Anger, Fear, Aggression (V) (Virtual Block 4) (PC Errata 2013 Master List slip)", 15),
    ],
}
PAGE = {p: (fam, d, lim) for fam, vs in FAMILIES.items() for d, p, lim in vs}
LINK_RX = re.compile(r"\{\{CardLink\|([^|}]+)|\[\[([^\[\]|#]+)")
UNDER_HEAD_RX = re.compile(r"^'''Under the Starting Effect'''\s*(?:\((\d+)\))?")


def in_force(family: str, date: str):
    """(page, limit) of the version in force on date (ISO, 'YYYY-MM' or 'YYYY'); None when the date cannot decide
    (no date, or a year / month that contains a version date)."""
    if not date:
        return None
    best = None
    for d, p, lim in FAMILIES[family]:
        if d and d.startswith(date) and len(date) < len(d):
            return None
        if not d or d <= date:
            best = (p, lim)
    return best


def under_count(text: str) -> int | None:
    lines = text.split("\n")
    for i, l in enumerate(lines):
        m = UNDER_HEAD_RX.match(l.strip())
        if not m:
            continue
        if m.group(1):
            return int(m.group(1))
        n = 0
        for s in (x.strip() for x in lines[i + 1:]):
            if s.startswith("'''") or s.startswith("=="):
                break
            q = re.match(r"^[*#]\s*(?:(\d+)\s*x\s+)?", s)
            if q:
                n += int(q.group(1) or 1)
        return n
    return None


def check(text: str, date: str) -> list[str]:
    """STARTING-EFFECT-VERSION / STARTING-EFFECT-COUNT warnings for one decklist (date: event date, ISO or year)."""
    out, seen = [], set()
    n = under_count(text)
    for m in LINK_RX.finditer(text):
        dest = (m.group(1) or m.group(2)).strip()
        if dest not in PAGE or dest in seen:
            continue
        seen.add(dest)
        fam, _, lim = PAGE[dest]
        want = in_force(fam, date)
        if want is None:
            out.append(f"STARTING-EFFECT-VERSION  {dest}: event date {date or 'unknown'} cannot decide between the "
                       f"versions of {fam} (12 cards before 6 April 2013, 15 from then): check the event page (work#1526)")
        elif want[0] != dest:
            out.append(f"STARTING-EFFECT-VERSION  links {dest} but on {date} the version in force was {want[0]} "
                       f"(up to {want[1]} cards under it) (work#1526)")
        if n is not None and n > lim:
            out.append(f"STARTING-EFFECT-COUNT  {n} cards Under the Starting Effect, but {dest} allows {lim}: check the "
                       "source and the event date, list for review (work#1526)")
    return out
