#!/usr/bin/env python3
"""Decklist "Outside the deck" format: shared rules for generators, the migration tool and the lint.

swccg-guild/work#1487 (sub-issue of #1415). Bill approved the format on 3 Dec 2026 (#1415 decisions A and C):

* Deck (60): the card-type groups as before, Starting Effect included. They total 60. A Defensive Shield the
  player put in the 60 stays there under a "Defensive Shield" type heading (decision C).
* Outside the deck: after the deck table, `=== Outside the deck ===`, the italic line OUTSIDE_INTRO, then
  '''Under the Starting Effect''' (whatever the era's Starting Effect text allowed underneath) and
  '''Other cards outside the deck''' (one bold sub-label per mechanism: Hidden Base systems, Jedi Tests
  (Strong Is Vader), Jabba's Prize (V), Dreadnaught-Class Heavy Cruiser (outside the game) ...).
* Source fidelity: a card whose sheet box differs from where it went keeps an inline note such as
  ''(listed in the sheet's Defensive Shields box)''. Unclear cards keep the sheet's placement (outside the
  deck) and get a Talk note; never guess.

Rules history (1415-work/rules-history.md):
  2001-10-31  Reflections III: Fear Is My Ally / An Unusual Amount Of Fear take up to 10 *cards*.
  2004-11-24  Virtual Set 8 Drop! (V) / Thrown Back (V): the first shields-only Starting Effects.
  2008-03-28  Virtual Set 15 Knowledge And Defense (V) / Anger, Fear, Aggression (V): 12 *cards* again.
  2016-11-16  PC errata "any number of Defensive Shields": shields only from here on, except cards whose own
              text sends them there (The Mythrol; Luke Skywalker, The Emperor's Prize from 2023-08-15).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Iterable

OUTSIDE_HEADING = "=== Outside the deck ==="
OUTSIDE_INTRO = "''Cards outside the deck do not count toward the 60-card deck.''"
UNDER_SE_LABEL = "'''Under the Starting Effect'''"
OTHER_LABEL = "'''Other cards outside the deck'''"

R3_DATE = "2001-10-31"
VS8_DATE = "2004-11-24"
VS15_DATE = "2008-03-28"
HB_OUTSIDE_DATE = "2012-08-01"      # AR 2.0: Hidden Base indicator "from outside your deck"
UNLIMITED_DATE = "2016-11-16"       # PC errata: Starting Effects take any number of Defensive Shields only
LUKE_EP_UNDER_SE_DATE = "2023-08-15"

# Starting Effects whose text takes any card from outside the deck (until UNLIMITED_DATE).
SE_ANY_CARDS = [
    "Fear Is My Ally", "An Unusual Amount Of Fear", "Sudden Impact (V)", "Ineffective Maneuver (V)",
    "Knowledge And Defense (V)", "Anger, Fear, Aggression (V)", "He's No Jedi", "Jabba, This Is Your Last Chance!",
]
# Original Virtual Set 8 Starting Effects that take Defensive Shields only.
SE_SHIELDS_ONLY = ["Drop! (V)", "Thrown Back (V)"]
SE_ALL = SE_ANY_CARDS + SE_SHIELDS_ONLY

# Original Virtual cards (2004-2008 era) that were played from under a Starting Effect; the wiki survey's
# "case 4" list: on 2006-2016 scan pages they were moved into the main type sections.
UNDER_SE_CANDIDATES = [
    "There'll Be Hell To Pay", "Something Special Planned For Them (V)", "What're You Tryin' To Push On Us?",
    "Strikeforce (V)", "Restricted Access (V)", "Abyssin Ornament (V)",
]

# Cards whose own text puts them outside the deck (never in the 60).
OUTSIDE_ONLY = ["Jabba's Prize", "Jabba's Prize (V)", "The Mythrol", "Luke Skywalker, The Emperor's Prize"]

# Cards deployed or played "from outside the game / your deck" by a later card's text (GEMP-era pools).
OUTSIDE_THE_GAME = [
    "Dreadnaught-Class Heavy Cruiser", "Lift Tube", "Dewback", "Imperial Pilot", "Corellian Corvette",
    "The Falcon, Junkyard Garbage", "Anakin Skywalker",
]

GROUP_SHIELDS = "shields"
GROUP_ADDITIONAL = "additional"
GROUP_FORTRESS = "hidden_fortress"
GROUP_JEDI_TESTS = "jedi_tests"
GROUP_OUTSIDE = "outside"           # "Outside deck (characters)" and similar


def norm(name: str) -> str:
    """Compare key for card names: casefold, drop accents, uniqueness dots, punctuation and spaces."""
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("’", "'").replace("•", "").replace("<>", "")
    return re.sub(r"[^a-z0-9()]", "", s.casefold())


def base_title(title: str) -> str:
    """Wiki article title without trailing disambiguators: 'Firepower (V) (Virtual Set 6: X) (Original)' ->
    'Firepower (V)'; 'Resistance (Defensive Shield)' -> 'Resistance'; 'Alter (Dark) (Premiere)' -> 'Alter'."""
    t = (title or "").split("#", 1)[0].strip()
    if " / " in t:
        t = t.split(" / ", 1)[0]
    while True:
        m = re.search(r"\s*\(([^()]*)\)$", t)
        if not m or m.group(1) == "V":
            return t
        t = t[: m.start()]


def _in(name: str, names: Iterable[str]) -> bool:
    k = norm(name)
    return any(norm(n) == k for n in names)


def group_kind(header: str) -> str | None:
    """Kind of an outside group from its header text, or None for a deck type group."""
    h = re.sub(r"\s+", " ", header.strip().strip("'").strip()).lower()
    h = re.sub(r"\s*\(\d+\)$", "", h)
    if re.fullmatch(r"(outside deck \()?(def(ensive)?\.? )?shields?\)?( \(.*\))?", h) or h == "def shields":
        return GROUP_SHIELDS
    if re.fullmatch(r"additional cards( from outside (reserve|the deck|deck))?( \(.*\))?", h):
        return GROUP_ADDITIONAL
    if re.fullmatch(r"hidden fortress( cards)?( \(.*\))?", h):
        return GROUP_FORTRESS
    if h in ("jedi tests", "jedi test (outside deck)"):
        return GROUP_JEDI_TESTS
    if re.fullmatch(r"outside (the )?deck \((?!defensive).+\)|outside (the )?deck", h):
        return GROUP_OUTSIDE
    return None


@dataclass
class DeckContext:
    date: str                       # ISO date of the event (YYYY-MM-DD); year-only pages use YYYY-07-01
    side: str                       # "Light" | "Dark" | ""
    deck_names: list[str]           # visible names of the cards in the Deck part
    source: str = "sheet"           # "sheet" (PC scan), "post" (DeckTech/forum post) or "gemp"
    fmt: str = ""

    def has(self, *names: str) -> bool:
        keys = {norm(base_title(n)) for n in self.deck_names} | {norm(n) for n in self.deck_names}
        return any(norm(n) in keys for n in names)

    def has_loose(self, *names: str) -> bool:
        """has(), also matching a (V) card written without "(V)" (sheets often drop it)."""
        return self.has(*names) or self.has(*[n.replace(" (V)", "") for n in names if "(V)" in n])

    @property
    def se_mode(self) -> str | None:
        """'any' when the Starting Effect in force took any card, 'shields' when only shields, None if no
        Starting Effect could exist or none is listed."""
        if self.date < R3_DATE:
            return None
        if self.date >= UNLIMITED_DATE:
            return "shields"
        if self.has(*SE_ANY_CARDS):
            return "any"
        if self.has(*SE_SHIELDS_ONLY) and VS8_DATE <= self.date:
            return "shields"
        if self.date >= VS15_DATE and self.has_loose("Knowledge And Defense (V)", "Anger, Fear, Aggression (V)"):
            return "any"    # VS15+ deck lists "Anger, Fear, Aggression" with no (V): only the (V) is a Starting Effect
        if self.date >= "2003-06-01" and self.has_loose("Sudden Impact (V)", "Ineffective Maneuver (V)"):
            return "any"
        if self.has_loose(*SE_SHIELDS_ONLY) and VS8_DATE <= self.date:
            return "shields"
        return None


@dataclass
class Placement:
    where: str                      # "under_se" | "other"
    sublabel: str = ""              # Other cards outside the deck: bold sub-label ("" = none)
    note: str = ""                  # inline source note, e.g. "listed in the sheet's Defensive Shields box"
    flags: list[str] = field(default_factory=list)


def source_note(src_group: str, is_shield: bool, source: str, placement_where: str) -> str:
    """Inline note when the sheet's box differs from where the card went (ticket: source fidelity)."""
    if source == "gemp":
        return ""
    box = {GROUP_SHIELDS: "Defensive Shields", GROUP_ADDITIONAL: "Additional cards"}.get(src_group)
    if not box:
        return ""
    if src_group == GROUP_SHIELDS and is_shield:
        return ""
    if src_group == GROUP_ADDITIONAL and is_shield and placement_where == "under_se":
        return "listed in the sheet's Additional cards box" if source == "sheet" else ""
    if source == "sheet":
        return f"listed in the sheet's {box} box"
    return f"posted with the {box}" if src_group == GROUP_SHIELDS else ""


def classify(name: str, card_type: str | None, is_shield: bool, ctx: DeckContext, src_group: str) -> Placement:
    """Where a card listed outside the 60 belongs (rules-history.md; ticket #1487 rules)."""
    def done(where: str, sub: str = "", flags: list[str] | None = None) -> Placement:
        p = Placement(where, sub, flags=flags or [])
        p.note = source_note(src_group, is_shield, ctx.source, where)
        return p

    se = ctx.se_mode
    if is_shield:
        return done("under_se")
    b = base_title(name)
    if _in(b, ["The Mythrol"]):
        return done("under_se")
    if _in(b, ["Luke Skywalker, The Emperor's Prize"]):
        if ctx.date >= LUKE_EP_UNDER_SE_DATE:
            return done("under_se")
        return done("other", "Luke Skywalker, The Emperor's Prize")
    if _in(b, ["Jabba's Prize", "Jabba's Prize (V)"]):
        return done("other", "Jabba's Prize (V)")
    is_system = card_type == "Location" and ":" not in b
    if is_system or src_group == GROUP_FORTRESS:
        if src_group == GROUP_FORTRESS or ctx.has("Hidden Fortress"):
            if is_system:
                return done("other", "Hidden Fortress systems")
            return done("other", "", ["unclear: non-system card in the Hidden Fortress box"])
        if ctx.has_loose("Rebel Planners (V)") and se == "any":
            return done("under_se")
        if ctx.has("Hidden Base") and (ctx.date >= HB_OUTSIDE_DATE or se != "any"):
            return done("other", "Hidden Base systems")
        if ctx.has("More Systems Will Rally To Our Cause"):
            return done("other", "More Systems Will Rally To Our Cause")
        if se == "any":
            return done("under_se")
        return done("other", "Hidden Base systems" if ctx.has("Hidden Base") else "",
                    [] if ctx.has("Hidden Base") else ["unclear: system with no Hidden Base or Hidden Fortress"])
    if (card_type or "").startswith("Jedi Test") or src_group == GROUP_JEDI_TESTS:
        if ctx.has("Strong Is Vader"):
            return done("other", "Jedi Tests (Strong Is Vader)")
        if ctx.has("Patience!"):
            return done("other", "Jedi Tests (Patience!)")
        if se == "any":
            return done("under_se")
        return done("other", "", ["unclear: Jedi Test with no Strong Is Vader or Patience!"])
    if se == "any":
        return done("under_se")
    if _in(b, OUTSIDE_THE_GAME):
        return done("other", f"{b} (outside the game)")
    why = "no Starting Effect that takes non-shields is listed" if se is None else \
        "the Starting Effect in force took Defensive Shields only"
    return done("other", "", [f"unclear: {b} outside the deck; {why}"])


# --------------------------------------------------------------------------------------------- rendering
@dataclass
class OutsideEntry:
    line: str                       # the card line as it will be written (list marker included)
    where: str                      # "under_se" | "other"
    sublabel: str = ""


def with_note(line: str, note: str) -> str:
    if not note or re.search(r"''\([^()]*\)''\s*$", line):
        return line
    return f"{line.rstrip()} ''({note})''"


def render_outside_block(entries: list[OutsideEntry], prose: list[str] | None = None) -> list[str]:
    """Lines (no trailing newline) of the Outside the deck block, in entry order within each sub-group."""
    under = [e for e in entries if e.where == "under_se"]
    other = [e for e in entries if e.where == "other"]
    out = [OUTSIDE_HEADING, OUTSIDE_INTRO]
    if under:
        out += ["", UNDER_SE_LABEL] + [e.line for e in under]
    if other:
        out += ["", OTHER_LABEL]
        out += [e.line for e in other if not e.sublabel]
        labels = list(dict.fromkeys(e.sublabel for e in other if e.sublabel))
        for lab in labels:
            out.append(f"* '''{lab}'''")
            for e in other:
                if e.sublabel == lab:
                    m = re.match(r"^([*#:]+)\s?(.*)$", e.line)
                    out.append(("*" + m.group(1) + " " + m.group(2)) if m else "** " + e.line)
    for p in prose or []:
        out += ["", p]
    return out


def card_line(qty: int, link: str, marker: str = "*", note: str = "", qty_style: str = "Nx") -> str:
    """One generator card line: '* 2x {{CardLink|...}}' (qty_style 'Nx' always prints the count)."""
    line = f"{marker} {qty}x {link}" if qty_style == "Nx" or qty != 1 else f"{marker} {link}"
    return with_note(line, note)


# ------------------------------------------------------------------------------- shield-legality hook (#1489)
ShieldPool = Callable[[str, str, str], "list[str] | None"]
_SHIELD_POOL: ShieldPool | None = None


def set_shield_pool_provider(fn: ShieldPool | None) -> None:
    """#1489 builds the dated shield-legality table. Register fn(side, fmt, date) -> [card line link text]
    (or None when unknown); it is used for sheets that say "all shields" from UNLIMITED_DATE on."""
    global _SHIELD_POOL
    _SHIELD_POOL = fn


def load_shield_table(path: str) -> ShieldPool:
    """Read #1489's table (CSV or TSV; columns side, format, legal_from, legal_until, link) into a provider.
    `link` is the wikitext of the card link, e.g. {{CardLink|Resistance (Defensive Shield)|Ref3-D-resistance.gif|label=Resistance}};
    an empty format matches every format, empty dates are open-ended."""
    import csv
    delim = "\t" if str(path).endswith((".tsv", ".txt")) else ","
    rows = list(csv.DictReader(open(path, encoding="utf-8"), delimiter=delim))

    def pool(side: str, fmt: str, date: str) -> list[str] | None:
        hits = [r["link"] for r in rows
                if r.get("side", "").lower() == side.lower()
                and (not r.get("format") or r["format"] == fmt)
                and (r.get("legal_from") or "0000") <= date < (r.get("legal_until") or "9999")]
        return hits or None
    return pool


def shield_pool(side: str, fmt: str, date: str) -> list[str] | None:
    return _SHIELD_POOL(side, fmt, date) if _SHIELD_POOL else None


ALL_SHIELDS_RX = re.compile(r"(?i)\ball (the |my |legal )?(defensive )?shields\b|\ball thems?\b")
