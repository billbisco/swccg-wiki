#!/usr/bin/env python3
"""Decklist "Outside the deck" format: shared rules for generators, the migration tool and the lint.

swccg-guild/work#1487 (sub-issue of #1415). Approved the format on 3 Dec 2026 (#1415 decisions A and C):

* Deck (60): the card-type groups as before, Starting Effect included. They total 60. A Defensive Shield the
  player put in the 60 stays there under a "Defensive Shield" type heading (decision C).
* Outside the deck: after the deck table, `=== Outside the deck ===`, the italic line OUTSIDE_INTRO, then
  '''Under the Starting Effect''' (whatever the era's Starting Effect text allowed underneath) and
  '''Other cards outside the deck''' (one bold sub-label per mechanism: Hidden Base systems, Jedi Tests
  (Strong Is Vader), Jabba's Prize (V), Dreadnaught-Class Heavy Cruiser (outside the game) ...).
* Compact layout (#1493, , v2; pilot, not yet the default): heading
  `=== Outside the deck (not part of the 60) ===` (no intro line); '''Under the Starting Effect''' (n) split into
  balanced flex columns (COLUMNS_OPEN / COLUMN_OPEN); every other group is one note line that says why the cards
  are there: '''Used by Hidden Base''' (one marks the Hidden Base planet; extra copies of 5 cards in the deck): ...,
  '''Used by Rite Of Passage (V)''': Lift Tube, '''Kept out of the deck by its own text''': Jabba's Prize,
  '''Also in the player's list''' (no card in the deck uses them): ... The deck table is cut into two even columns
  (balance_columns / rebalance_table; lint COLUMN-BALANCE).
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

# Classic layout (3 Dec 2026, #1487): heading, italic intro line, Under the Starting Effect and
# Other cards outside the deck labels, `* '''Sub-label'''` / `** card` nesting.
OUTSIDE_HEADING_CLASSIC = "=== Outside the deck ==="
OUTSIDE_INTRO = "''Cards outside the deck do not count toward the 60-card deck.''"
UNDER_SE_LABEL = "'''Under the Starting Effect'''"
OTHER_LABEL_CLASSIC = "'''Other cards outside the deck'''"

# Compact layout (#1493; v2 after his pilot review the same day): the intro is folded into the
# heading; the Under the Starting Effect list is split into balanced side-by-side columns (flex boxes, so every column
# starts level and a phone stacks them); every other outside group gets a label that says why the cards are there,
# from card text: "Used by Hidden Base", "Used by Rite Of Passage (V)", "Kept out of the deck by its own text", and
# last "Also in the player's list (no card in the deck uses them)". v3: those groups are column blocks
# like the Starting Effect list, not inline lines, and all groups share one column grid so their columns line up
# down the page (a 2-box group fills the first 2 of the shields' 3 columns). No "listed in the sheet's ... box"
# notes. Pilot first: LAYOUT stays "classic" for generators and the migration until the rollout is approved.
OUTSIDE_TITLE_COMPACT = "Outside the deck (not part of the 60)"
OUTSIDE_HEADING_COMPACT = f"=== {OUTSIDE_TITLE_COMPACT} ==="
OTHER_LABEL_COMPACT = "'''Other'''"         # read only (v1 pilot pages); v2 writes ALSO_LABEL lines instead
COLUMNS_OPEN = ('<div class="decklist-outside" style="display:grid; '
                'grid-template-columns:repeat(auto-fill, minmax(18em, 1fr)); column-gap:2em;">')
COLUMN_OPEN = "<div>"               # read back: any <div ...> line (v2 pilot pages used flex boxes)
COLUMNS_CLOSE = "</div>"
LAYOUT = "compact"                  # "classic" | "compact" (compact = v3, the default since the 7 Dec 2026 rollout, #1493)

# Why a non-shield card sits outside the deck: the card whose text uses it there (gemp-out-of-game.md table,
# checked against the swccg-gemp card classes). Keys are the classify() sub-labels.
SUBLABEL_USER = {
    "Hidden Base systems": ("Hidden Base", "one marks the Hidden Base planet"),
    "Hidden Fortress systems": ("Hidden Fortress", "face down under it"),
    "More Systems Will Rally To Our Cause": ("More Systems Will Rally To Our Cause", ""),
    "Jedi Tests (Strong Is Vader)": ("Strong Is Vader", ""),
    "Jedi Tests (Patience!)": ("Patience!", ""),
}
# "<card> (outside the game)" sub-labels: the card whose text brings it in "from outside your deck".
OUTSIDE_GAME_USER = {
    "Dreadnaught-Class Heavy Cruiser": "Not Within Sight Or Reach",
    "Lift Tube": "Rite Of Passage (V)",
    "Corellian Corvette": "Balanced Attack & Darklighter Spin",
    "Imperial Pilot": "Warrant Officer Bachenkall",
    "Dewback": "TD-4445",
    "Anakin Skywalker": "His Destiny",
    "The Falcon, Junkyard Garbage": "My Parents Were Strong",
}
SELF_OUTSIDE_SUBLABELS = ("Jabba's Prize (V)", "Luke Skywalker, The Emperor's Prize")
USED_BY = "Used by "
SELF_LABEL = "Kept out of the deck by its own text"
ALSO_LABEL = "Also in the player's list"
ALSO_REASON = "no card in the deck uses them"

# Back-compatible names (classic layout).
OUTSIDE_HEADING = OUTSIDE_HEADING_CLASSIC
OTHER_LABEL = OTHER_LABEL_CLASSIC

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
    """Inline note when the sheet's box differs from where the card went. such notes ("listed in
    the sheet's Defensive Shields box") are not value added, so none is written."""
    return ""
    if source == "gemp":  # pre-6-Dec behaviour, kept for reference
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
    reason: str = ""                # compact note line read back from a page: its reason text


def with_note(line: str, note: str) -> str:
    if not note or re.search(r"''\([^()]*\)''\s*$", line):
        return line
    return f"{line.rstrip()} ''({note})''"


_QTY_RX = re.compile(r"^([*#:]+)\s*(?:(\d+)\s*[x×]\s+)?(.*)$")
_LINK_RX = re.compile(r"\{\{CardLink\|([^|}]+)|\[\[([^\]|]+)")


def entry_qty(line: str) -> int:
    m = _QTY_RX.match(line)
    return int(m.group(2)) if m and m.group(2) else 1


def entry_key(line: str) -> str:
    """Compare key of an entry's card: its link target (CardLink or wikilink), else its text."""
    m = _LINK_RX.search(line)
    if m:
        return norm((m.group(1) or m.group(2)).strip())
    q = _QTY_RX.match(line)
    return norm(re.sub(r"''\([^()]*\)''\s*$", "", q.group(3) if q else line))


def inline_item(line: str) -> str:
    """'* 1x {{CardLink|X|x.gif}}' -> '{{CardLink|X|x.gif}}'; '** 2x [[Y]]' -> '2x [[Y]]'."""
    m = _QTY_RX.match(line)
    if not m:
        return line.strip()
    q = int(m.group(2)) if m.group(2) else 1
    return (f"{q}x " if q > 1 else "") + m.group(3).strip()


def split_items(s: str) -> list[str]:
    """Split an inline group's items on ', ' outside {{ }} and [[ ]] (card labels have commas)."""
    out, cur, depth, i = [], "", 0, 0
    while i < len(s):
        two = s[i:i + 2]
        if two in ("{{", "[["):
            depth += 1
            cur += two
            i += 2
        elif two in ("}}", "]]"):
            depth = max(0, depth - 1)
            cur += two
            i += 2
        elif two == ", " and depth == 0:
            out.append(cur.strip())
            cur = ""
            i += 2
        else:
            cur += s[i]
            i += 1
    if cur.strip():
        out.append(cur.strip())
    return out


def _render_classic(entries: list[OutsideEntry], prose: list[str] | None) -> list[str]:
    under = [e for e in entries if e.where == "under_se"]
    other = [e for e in entries if e.where == "other"]
    out = [OUTSIDE_HEADING_CLASSIC, OUTSIDE_INTRO]
    if under:
        out += ["", UNDER_SE_LABEL] + [e.line for e in under]
    if other:
        out += ["", OTHER_LABEL_CLASSIC]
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


def chunk_sizes(n: int) -> list[int]:
    """Balanced column sizes for a list of n lines: 1 column up to 4, 2 up to 10, else 3."""
    k = 1 if n <= 4 else 2 if n <= 10 else 3
    return [n // k + (1 if i < n % k else 0) for i in range(k)]


def _columns(lines: list[str]) -> list[str]:
    """A list split into balanced flex columns. Numbered lines become bullets (each column would restart at 1);
    the order is kept."""
    lines = [_SOURCE_NOTE_RX.sub("", l) for l in lines]
    lines = [re.sub(r"^#+", "*", l) if l.startswith("#") else l for l in lines]
    out = [COLUMNS_OPEN]
    i = 0
    for size in chunk_sizes(len(lines)):
        out += [COLUMN_OPEN] + lines[i:i + size] + [COLUMNS_CLOSE]
        i += size
    return out + [COLUMNS_CLOSE]


def _deck_has(deck_names: Iterable[str] | None, card: str) -> bool:
    keys = set()
    for n in deck_names or []:
        keys |= {norm(n), norm(base_title(n))}
    return norm(card) in keys or norm(base_title(card)) in keys


def note_group(sublabel: str, deck_names: Iterable[str] | None, reason: str = "") -> tuple[str, str]:
    """(label, reason) of the note line for an outside group (compact layout). sublabel is classify()'s sub-label,
    "" for cards with no known use, or a label read back from a compact page (kept with its reason)."""
    if sublabel in SUBLABEL_USER:
        user, why = SUBLABEL_USER[sublabel]
        if _deck_has(deck_names, user):
            return USED_BY + user, why
        return ALSO_LABEL, ALSO_REASON
    m = re.fullmatch(r"(.+) \(outside the game\)", sublabel)
    if m:
        user = OUTSIDE_GAME_USER.get(m.group(1))
        if user and _deck_has(deck_names, user):
            return USED_BY + user, ""
        return ALSO_LABEL, ALSO_REASON
    if sublabel in SELF_OUTSIDE_SUBLABELS:
        return SELF_LABEL, ""
    if not sublabel or OTHER_RX.match(sublabel):
        return ALSO_LABEL, ALSO_REASON
    return sublabel, reason


def _render_compact(entries: list[OutsideEntry], prose: list[str] | None,
                    deck_names: Iterable[str] | None) -> list[str]:
    under = [e for e in entries if e.where == "under_se"]
    deck_keys = {norm(n) for n in deck_names or []}
    notes: dict[str, tuple[str, list[OutsideEntry]]] = {}
    for e in entries:
        if e.where != "other":
            continue
        label, why = note_group(e.sublabel, deck_names, e.reason)
        notes.setdefault(label, (why, []))[1].append(e)
    order = sorted(notes, key=lambda l: (l == ALSO_LABEL, l == SELF_LABEL, 0))
    groups: list[list[str]] = []
    if under:
        groups.append([f"{UNDER_SE_LABEL} ({sum(entry_qty(e.line) for e in under)})"] + _columns([e.line for e in under]))
    for label in order:
        why, es = notes[label]
        bits = [why] if why else []
        verbatim = any(e.reason for e in es)     # read back from a v3 block: keep the page's own reason
        if not verbatim and deck_keys and all(entry_key(e.line) in deck_keys for e in es):
            n = sum(entry_qty(e.line) for e in es)
            bits.append("an extra copy of a card in the deck" if n == 1 else f"extra copies of {n} cards in the deck")
        paren = f" ''({'; '.join(bits)})''" if bits else ""
        n = sum(entry_qty(e.line) for e in es)
        groups.append([f"'''{label}''' ({n}){paren}"] + _columns([e.line for e in es]))
    out = [OUTSIDE_HEADING_COMPACT]
    for n, g in enumerate(groups):
        out += ([] if n == 0 else [""]) + g
    for p in prose or []:
        out += ["", p]
    return out


def render_outside_block(entries: list[OutsideEntry], prose: list[str] | None = None,
                         deck_names: Iterable[str] | None = None, layout: str | None = None) -> list[str]:
    """Lines (no trailing newline) of the Outside the deck block, in entry order within each sub-group.
    layout: "classic" or "compact" (default: module LAYOUT). deck_names: link targets of the Deck part's cards;
    with the compact layout a sub-labelled group whose cards are all in the deck says so on its line."""
    if (layout or LAYOUT) == "compact":
        return _render_compact(entries, prose, deck_names)
    return _render_classic(entries, prose)


_LABEL_LINE_RX = re.compile(r"^'''(.+?)'''\s*(?:\(\d+\))?\s*(?:''\((.*?)\)'')?\s*:?\s*$")
# Source notes written before the 6 Dec 2026 ruling; stripped when a block is read back.
_SOURCE_NOTE_RX = re.compile(r"\s*''\((?:listed in the sheet's [^()]* box|posted with the [^()]*)\)''")
_OLD_SUB_RX = re.compile(r"^\* '''(.+)'''\s*$")
_INLINE_RX = re.compile(r"^'''(.+?)'''(?:\s*\((.*?)\))?\s*:\s*(\S.*)$")
_DUP_RX = re.compile(r"(?:;\s*)?(?:an extra copy of a card|extra copies of \d+ cards) in the deck")
_CARD_LINE_RX = re.compile(r"^[*#]+")
UNDER_RX = re.compile(r"(?i)^under the starting effect\b")
OTHER_RX = re.compile(r"(?i)^other(?: cards outside the deck)?$")
OUTSIDE_HEADING_RX = re.compile(r"^===\s*Outside the deck\b.*?===\s*$")


def block_layout(heading: str) -> str:
    """'compact' when an Outside the deck heading has the compact title, else 'classic'."""
    return "compact" if norm(heading.strip().strip("=").strip()) == norm(OUTSIDE_TITLE_COMPACT) else "classic"


def parse_outside_block(lines: list[str]) -> tuple[list[OutsideEntry], list[str]]:
    """Lines of an Outside the deck block after its heading (classic or compact) -> (entries, prose).
    Entries come back as list lines ('* ...'; classic nested '** ' loses one level), so a block can be
    re-rendered in either layout."""
    entries: list[OutsideEntry] = []
    prose: list[str] = []
    where, sub, why = "other", "", ""
    for l in lines:
        l = _SOURCE_NOTE_RX.sub("", l)
        s = l.strip()
        if not s or l == OUTSIDE_INTRO or s.startswith("<div") or s == "</div>":
            continue
        m = _LABEL_LINE_RX.match(l)
        if m:
            lab = m.group(1).strip()
            if UNDER_RX.match(lab):
                where, sub = "under_se", ""
            elif OTHER_RX.match(lab):
                where, sub = "other", ""
            else:
                where, sub = "other", lab
            # v3 block label read back: its reason is kept word for word (an editor may have corrected it, e.g.
            # Barry Alperstein 2009, the Hidden Fortress systems are also in the 60)
            why = (m.group(2) or "").strip()
            continue
        m = _OLD_SUB_RX.match(l)
        if m:
            where, sub = "other", m.group(1).strip()
            continue
        m = _INLINE_RX.match(l)
        if m:
            why = _DUP_RX.sub("", m.group(2) or "").strip("; ").strip()
            for it in split_items(m.group(3)):
                entries.append(OutsideEntry("* " + it, "other", m.group(1).strip(), why))
            where, sub = "other", ""
            continue
        mm = _CARD_LINE_RX.match(l)
        if mm:
            line = l
            if sub and len(mm.group(0)) >= 2 and l.startswith("*"):
                line = l[1:].lstrip() if l[1:2] == " " else l[1:]
            entries.append(OutsideEntry(line, where, sub, why if sub else ""))
            continue
        prose.append(l)
    return entries, prose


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


# ------------------------------------------------------------------------------- deck table columns (#1493)
# Decklists skill, (and 5 Dec 2026, #1493): the card-type blocks keep their order and one cut
# splits them into the two table columns so the line counts (header + card lines) are as even as possible.
TABLE_START_RX = re.compile(r'^\{\|\s*class="wikitable"')
CELL_RX = re.compile(r'^\|\s*style="[^"]*width:\s*50%[^"]*"\s*\|\s*$')
TYPE_HEADER_RX = re.compile(r"^'''(?!')(.+?)'''\s*$")


def type_blocks(lines: list[str]) -> list[list[str]]:
    """Split column lines into type blocks: each starts at a '''Type''' line and keeps the lines after it (blank
    lines included) up to the next header. Lines before the first header stay with the first block."""
    blocks: list[list[str]] = []
    for l in lines:
        if TYPE_HEADER_RX.match(l) or not blocks:
            blocks.append([l])
        else:
            blocks[-1].append(l)
    return blocks


def block_size(b: list[str]) -> int:
    return sum(1 for l in b if l.strip())


def best_cut(sizes: list[int]) -> int:
    """Blocks on the left (1..n-1) for the most even split; ties: more blocks on the left."""
    if len(sizes) < 2:
        return len(sizes)
    total = sum(sizes)
    return min(range(1, len(sizes)), key=lambda k: (abs(2 * sum(sizes[:k]) - total), -k))


def type_sort_key(block: list[str]) -> str:
    m = TYPE_HEADER_RX.match(block[0]) if block else None
    return re.sub(r"^[^A-Za-z0-9]+", "", (m.group(1) if m else block[0] if block else "")).casefold()


# ------------------------------------------------------------------------ heading order (work#1554)
# One standard for every decklist deck table: '''Objective''' first (the rules deploy it first at the start of the
# game: Advanced Rulebook "A player who has an Objective card in his deck must start with it"), then every other card
# type heading in alphabetical order. Mission sorts alphabetically: Missions deploy only during the deploy phase
# (AR 2.0 ch. 9); a [Setup] Mission comes out at the start only through an optional Starting Interrupt, like the
# Effects and sites Starting Interrupts deploy. Headings that are not card types ("Not identified", "Unknown") go last.
CARD_TYPES = ["Admiral's Order", "Character", "Creature", "Defensive Shield", "Device", "Effect", "Epic Event",
              "Game Aid", "Interrupt", "Jedi Test", "Location", "Mission", "Objective", "Podracer", "Starship",
              "Vehicle", "Weapon"]
_TYPE_CANON = {t.casefold(): t for t in CARD_TYPES}
_TYPE_CANON.update({t.casefold() + "s": t for t in CARD_TYPES})
_TYPE_CANON.update({"admirals order": "Admiral's Order", "admiral's orders": "Admiral's Order",
                    "admirals orders": "Admiral's Order"})
FIRST_TYPE = "Objective"


def canon_type(header: str | None) -> str | None:
    """The card type a heading names ('Characters' -> 'Character', "Admiral'S Order" -> "Admiral's Order"), or None."""
    h = re.sub(r"\s+", " ", (header or "").replace("’", "'")).strip().casefold()
    return _TYPE_CANON.get(h)


def heading_order_key(header: str | None) -> tuple[int, str]:
    """Sort key of a deck-table heading: Objective, then card types A-Z, then non-type headings A-Z.
    None (lines before the first heading) sorts first."""
    if header is None:
        return (-1, "")
    t = canon_type(header)
    if t == FIRST_TYPE:
        return (0, "")
    name = t or header
    return (1 if t else 2, re.sub(r"^[^A-Za-z0-9]+", "", name).casefold())


def block_header(block: list[str]) -> str | None:
    m = TYPE_HEADER_RX.match(block[0]) if block else None
    return m.group(1).strip() if m else None


def block_order_key(block: list[str]) -> tuple[int, str]:
    return heading_order_key(block_header(block))


def headings_in_order(headers: list[str | None]) -> bool:
    keys = [heading_order_key(h) for h in headers if h is not None]
    return keys == sorted(keys)


def order_table(lines: list[str], start: int = 0, stop: int | None = None,
                line_type: Callable[[str], str | None] | None = None) -> tuple[list[str], str]:
    """Put the deck table's heading blocks in the standard order and re-cut the columns at best_cut. Card lines,
    links and each block's own lines are kept. Returns (lines, status): 'ok' (already in order: unchanged),
    'ordered', 'no-table' or 'skip-headerless'.
    Card lines with no heading after the first block (a type split across the two columns with the heading only on
    the left): with line_type (card line -> its linked page's card type) they join the group of that type when all
    of them link one type and the table has that group; otherwise the table is left alone ('skip-headerless')."""
    t = find_table_columns(lines, start, stop)
    if not t:
        return lines, "no-table"
    blocks: list[list[str]] = []
    orphans: list[list[str]] = []
    for i, b in enumerate(t.blocks):
        if block_header(b) is None:
            if not block_size(b):
                continue                    # blank lines at the top of a cell
            if i:
                orphans.append(b)
                continue
        blocks.append(b)
    for b in orphans:
        types = {line_type(l) for l in b if l.strip()} if line_type else {None}
        home = [x for x in blocks if len(types) == 1 and canon_type(block_header(x)) == next(iter(types)) is not None]
        if len(home) != 1:
            return lines, "skip-headerless"
        h = home[0]
        while h and not h[-1].strip():
            h.pop()
        h += [l for l in b if l.strip()] + [""]
    if not orphans and headings_in_order([block_header(b) for b in blocks]):
        return lines, "ok"
    spaced = any(b and not b[-1].strip() for b in t.blocks[:-1])
    blocks = sorted(blocks, key=block_order_key)          # stable: a heading used twice keeps its own order
    k = best_cut([block_size(b) for b in blocks])

    def col(bs: list[list[str]]) -> list[str]:
        out: list[str] = []
        for n, b in enumerate(bs):
            b = list(b)
            while b and not b[-1].strip():
                b.pop()
            if n and spaced and out and out[-1].strip():
                out.append("")
            out += b
        return out
    new = lines[: t.start] + col(blocks[:k]) + [lines[t.mid]] + col(blocks[k:]) + lines[t.end:]
    return new, "ordered"


def balance_columns(left: str, right: str, sort: bool = True) -> tuple[str, str]:
    """Generators: re-cut two column texts. sort=True puts the type blocks in the standard heading order first
    (Objective, then the other types A-Z: heading_order_key); blocks are joined with one blank line."""
    blocks = [b for b in type_blocks(left.split("\n")) + type_blocks(right.split("\n")) if block_size(b)]
    if sort:
        blocks.sort(key=block_order_key)
    k = best_cut([block_size(b) for b in blocks])

    def join(bs: list[list[str]]) -> str:
        return "\n\n".join("\n".join(x for x in b if x.strip()) for b in bs)
    return join(blocks[:k]), join(blocks[k:])


@dataclass
class TableColumns:
    start: int                      # first line of the left cell content
    mid: int                        # the second cell's `| style=...` line
    end: int                        # the table's `|}` line
    blocks: list[list[str]]
    cut: int                        # blocks in the left column now

    @property
    def sizes(self) -> list[int]:
        return [block_size(b) for b in self.blocks]

    def split(self, k: int) -> tuple[int, int]:
        s = self.sizes
        return sum(s[:k]), sum(s[k:])


def find_table_columns(lines: list[str], start: int = 0, stop: int | None = None) -> TableColumns | None:
    """The first two-column (50%/50%) wikitable in lines[start:stop], or None."""
    stop = len(lines) if stop is None else stop
    for i in range(start, stop):
        if not TABLE_START_RX.match(lines[i]):
            continue
        cells, end = [], None
        for j in range(i + 1, stop):
            if lines[j].startswith("{|"):
                break                       # nested table: not a deck table
            if CELL_RX.match(lines[j]):
                cells.append(j)
            elif lines[j].startswith("|}"):
                end = j
                break
            elif lines[j].startswith("|-") and cells:
                break                       # a second row: not the deck layout
        if end is None or len(cells) != 2:
            continue
        left, right = lines[cells[0] + 1: cells[1]], lines[cells[1] + 1: end]
        lb, rb = type_blocks(left), type_blocks(right)
        return TableColumns(cells[0] + 1, cells[1], end, lb + rb, len(lb))
    return None


def column_balance(lines: list[str], start: int = 0, stop: int | None = None) -> dict | None:
    """{left, right, best_left, best_right, max_block, unbalanced} for the deck table, or None.
    unbalanced: another single cut is more even AND the columns differ by more than 25% of the longer one or by
    more than the biggest type block (lint COLUMN-BALANCE)."""
    t = find_table_columns(lines, start, stop)
    if not t or len(t.blocks) < 2:
        return None
    l, r = t.split(t.cut)
    bl, br = t.split(best_cut(t.sizes))
    diff, best = abs(l - r), abs(bl - br)
    big = max(t.sizes)
    return {"left": l, "right": r, "best_left": bl, "best_right": br, "max_block": big,
            "unbalanced": diff > best and (diff > 0.25 * max(l, r) or diff > big)}


def rebalance_table(lines: list[str], start: int = 0, stop: int | None = None) -> tuple[list[str], bool]:
    """Re-cut the deck table at the best single cut, keeping the page's block order and its own blank-line style."""
    t = find_table_columns(lines, start, stop)
    if not t or len(t.blocks) < 2:
        return lines, False
    k = best_cut(t.sizes)
    if k == t.cut or t.split(k) == t.split(t.cut):
        return lines, False
    spaced = any(not b[-1].strip() for b in t.blocks[:-1] if b)

    def col(bs: list[list[str]]) -> list[str]:
        out: list[str] = []
        for n, b in enumerate(bs):
            b = list(b)
            while b and not b[-1].strip():
                b.pop()
            if n and spaced and out and out[-1].strip():
                out.append("")
            out += b
        return out
    new = lines[: t.start] + col(t.blocks[:k]) + [lines[t.mid]] + col(t.blocks[k:]) + lines[t.end:]
    return new, True
