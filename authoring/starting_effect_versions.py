"""Starting Effects whose limit of cards under them changed by errata (swccg-guild/work#1526).

A decklist links the version in force on its event date: the latest version dated on or before the event. Dates come from
each version page and its sources (Template:Card errata/<family> column dates):
  Knowledge And Defense (V) / Anger, Fear, Aggression (V), Virtual Legacy (Virtual Block 4):
    Original  - Virtual Block 4 release sheet, official text as of 7 December 2009: "up to 12 cards"
    PC-E1     - PC Virtual Cards Master List, official text as of 27 April 2013: "up to 15 cards". In tournament use by
                6 April 2013 (swccg-guild/work#1542: PC forum t=49082, the TD of that day's Grand Series event ruled 15
                "8.3 legal"; 32 of the 39 Day 1 decklists of the 2013 Texas Mini Worlds, 19-21 April 2013, put 15 under
                it). The announcement itself is not archived; the version page has |released=by 6 April 2013.
  Knowledge And Defense (V) / Anger, Fear, Aggression (V), Virtual Modern (Virtual Set 0; work#1544):
    Set 0      - Virtual Set 0, released 24 September 2014: "up to 15 cards". Also the card in force at the 2014 Reset
                 Beta events (21 Aug and 12 Sep 2014, before the release): the earliest Modern version (beta text)
    PC-E 2016  - PC errata post, 16 November 2016: any number of Defensive Shields under it
    Remastered - Holotable commit ab74419, 31 July 2022 (AFA page: "by 1 August 2022"); same text as 2016
  The Modern line is its own family key ("... (Modern)"), so a Legacy deck never moves to a Modern page or back.
  Other starting Effects (GEMP AbstractStartingEffect: Sudden Impact (V), Ineffective Maneuver (V), He's No Jedi,
  Jabba, This Is Your Last Chance!, Fear Is My Ally, An Unusual Amount Of Fear) have no version dated 2014 or later:
  every 2014-2026 decklist already links the version in force (work#1544 scan, 8 Dec 2026).
Checked and unchanged (no limit change, so not listed): He's No Jedi, Jabba, This Is Your Last Chance! (5 cards in every
version), Ineffective Maneuver (V) / Sudden Impact (V) (5 cards; "up to 5" -> "with 5" in 2006, same limit), Virtual Set 15
K&D / AFA (12 cards, one version).
"""
from __future__ import annotations

import re

# family -> [(version date ISO or "" for the first version, page title, limit; None = any number of shields)]
FAMILIES = {
    "Knowledge And Defense (V)": [
        ("", "Knowledge And Defense (V) (Virtual Block 4)", 12),
        ("2013-04-06", "Knowledge And Defense (V) (Virtual Block 4) (PC Errata 2013 Master List slip)", 15),
    ],
    "Anger, Fear, Aggression (V)": [
        ("", "Anger, Fear, Aggression (V) (Virtual Block 4)", 12),
        ("2013-04-06", "Anger, Fear, Aggression (V) (Virtual Block 4) (PC Errata 2013 Master List slip)", 15),
    ],
    "Knowledge And Defense (V) (Modern)": [
        ("", "Knowledge And Defense (V)", 15),
        ("2016-11-16", "Knowledge And Defense (V) (PC Errata 2016 errata post)", None),
        ("2022-07-31", "Knowledge And Defense (V) (Remastered)", None),
    ],
    "Anger, Fear, Aggression (V) (Modern)": [
        ("", "Anger, Fear, Aggression (V)", 15),
        ("2016-11-16", "Anger, Fear, Aggression (V) (PC Errata 2016 errata post)", None),
        ("2022-07-31", "Anger, Fear, Aggression (V) (Remastered)", None),
    ],
}
MODERN_CHANGES = "Set 0 from 2014, PC errata 16 November 2016, Remastered 31 July 2022"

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
        if not date and fam.endswith("(Modern)"):
            continue  # undated page (draft, test fixture): the plain Set 0 link is the default, nothing to decide
        want = in_force(fam, date)
        if want is None:
            out.append(f"STARTING-EFFECT-VERSION  {dest}: event date {date or 'unknown'} cannot decide between the "
                       f"versions of {fam} ({MODERN_CHANGES if fam.endswith('(Modern)') else '12 cards before 6 April 2013, 15 from then'}): "
                       "check the event page (work#1526, #1544)")
        elif want[0] != dest:
            under = f"up to {want[1]} cards under it" if want[1] else "any number of Defensive Shields under it"
            out.append(f"STARTING-EFFECT-VERSION  links {dest} but on {date} the version in force was {want[0]} "
                       f"({under}) (work#1526, #1544)")
        if n is not None and lim is not None and n > lim:
            out.append(f"STARTING-EFFECT-COUNT  {n} cards Under the Starting Effect, but {dest} allows {lim}: check the "
                       "source and the event date, list for review (work#1526)")
    return out
