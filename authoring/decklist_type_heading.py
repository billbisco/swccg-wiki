#!/usr/bin/env python3
"""Decklist type headings follow the linked card page (swccg-guild/work#1527).

Every card line in a decklist's deck table sits under the '''Type''' heading that matches the |type= of the card page
the line links (after redirects). Mission is its own heading (never Objective). The heading never comes from the
printed card name, a hand-kept name -> type table or the GEMP category of another card with the same title:
those put [[Spice Mine Operations]] (a Mission) under Objective, the Virtual Block 6 Revenge Of The Sith (an Effect)
under Epic Event (the 2022 Virtual Set 17 card of that title is an Epic Event) and Knowledge And Defense (V) (a
Starting Effect) under Interrupt (the Decipher card is a Lost Interrupt) on 2013 Match Play Championship Day 1
Jeremy G DS Kessel.

  check(text, idx)  -> list of Issue (lint: TYPE-HEADING; UNTYPED-GROUP for a non-type heading whose lines link no
                       card page, e.g. "Not identified")
  fix(text, idx)    -> (new text, changes, notes): moves each mismatched line to its type's group (creating or
                       renaming the group), drops emptied groups, keeps every line's text (the link and label are
                       never changed), puts the groups in the standard order and re-cuts the columns when the
                       order changed or the table is uneven (lint COLUMN-BALANCE).
  order(text, idx) -> (new text, status): the standard heading order only (work#1554).

Heading order (work#1554): '''Objective''' first, then every other card type A-Z (Admiral's Order,
Character, Creature, Defensive Shield, Device, Effect, Epic Event, Interrupt, Jedi Test, Location, Mission, Podracer,
Starship, Vehicle, Weapon), then non-type headings ("Not identified", "Unknown"). Mission is not a starting card
(AR 2.0: "Missions deploy on table for free, but only during your deploy phase"). Lint: HEADING-ORDER.

`idx` is a decklist_card_index.CardIndex (type_of / target / info). Lines that link no card page, and an Effect line
that links a Defensive Shield page (or the reverse), are left where they are: which version the line links is
another story's call (work#1492 rule 11, #1526, #1529b); fix() lists them in notes.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import decklist_outside as do  # noqa: E402
from decklist_outside_migrate import parse_card  # noqa: E402

CARD_TYPES = do.CARD_TYPES
_CANON = {t.casefold(): t for t in CARD_TYPES}
_CANON.update({t.casefold() + "s": t for t in CARD_TYPES})
_CANON.update({"admirals order": "Admiral's Order", "admiral's orders": "Admiral's Order",
               "admirals orders": "Admiral's Order", "jedi tests": "Jedi Test", "epic events": "Epic Event"})
# Shield/Effect pairs: the heading may be right and the link the wrong version (work#1492 rule 11): never move.
VERSION_PAIRS = [{"Effect", "Defensive Shield"}]


def canon_heading(header: str) -> str | None:
    """The card type a heading names ('Characters' -> 'Character', "Admiral'S Order" -> "Admiral's Order"), or
    None when it is not a card type ('Not identified', 'Unknown', 'Starfighter', 'Jedi Test #5')."""
    h = re.sub(r"\s+", " ", (header or "").replace("’", "'")).strip().casefold()
    return _CANON.get(h)


@dataclass
class Issue:
    code: str           # TYPE-HEADING | UNTYPED-GROUP | VERSION-PAIR
    header: str
    line: str
    dest: str
    want: str | None    # the card page's type (None for UNTYPED-GROUP)

    def __str__(self) -> str:
        if self.code == "HEADING-ORDER":
            return (f"HEADING-ORDER  deck table headings read {self.line}; the standard is Objective first, then the "
                    "other card types A-Z (work#1554; decklist_type_heading.order)")
        if self.code == "TYPE-HEADING" and not self.line:
            return f"TYPE-HEADING  heading '{self.header}' is not spelled as the card type '{self.want}'"
        if self.code == "TYPE-HEADING":
            return (f"TYPE-HEADING  {self.dest} is a {self.want} (its card page's |type=) but is listed under "
                    f"'{self.header}' (work#1527)")
        if self.code == "VERSION-PAIR":
            return (f"VERSION-PAIR  {self.dest} is a {self.want} page listed under '{self.header}': check which "
                    "version the line should link (work#1492 rule 11); the heading is left alone")
        return f"UNTYPED-GROUP  '{self.header}' is not a card type and its lines link no card page: {self.line[:70]}"


def _type(idx, dest: str) -> str | None:
    if not dest or idx is None:
        return None
    t = idx.type_of(dest)
    return t if t in CARD_TYPES else None


KNOWN_RX = re.compile(r"^==\s*Known cards\s*==\s*$", re.I)


def _region(lines: list[str]) -> tuple[int, int] | None:
    """(start, stop) of == Decklist == (or == Known cards ==, the partial lists from tournament reports); for a
    bare table from a generator the whole text; None when the page has neither."""
    from decklist_outside_migrate import LEVEL2_RX, parse_page
    pg = parse_page("\n".join(lines))
    if pg.rs >= 0:
        return pg.rs, pg.re_
    for i, l in enumerate(lines):
        if KNOWN_RX.match(l):
            j = next((j for j in range(i + 1, len(lines)) if LEVEL2_RX.match(lines[j])), len(lines))
            return i, j
    if lines and lines[0].startswith("{|"):
        return 0, len(lines)
    return None


def _table(lines: list[str]):
    """The deck table (TableColumns) inside == Decklist == (or == Known cards ==, or for a bare table from a
    generator the first two-column table), or None."""
    r = _region(lines)
    return do.find_table_columns(lines, r[0], r[1]) if r else None


def _line_type(idx):
    if idx is None:
        return None

    def f(line: str) -> str | None:
        c = parse_card(0, line)
        return _type(idx, c.dest) if c else None
    return f


def order(text: str, idx=None) -> tuple[str, str]:
    """Standard heading order (Objective first, then A-Z) and an even re-cut; nothing else changes. Returns
    (text, status) with status from decklist_outside.order_table. With idx, card lines left without a heading at
    the top of the right column join their type's group."""
    lines = text.split("\n")
    r = _region(lines)
    if not r:
        return text, "no-table"
    new, status = do.order_table(lines, r[0], r[1], _line_type(idx))
    return "\n".join(new), status


_IDX = None


def regroup_table(table: str, idx=None) -> str:
    """Generators: regroup a rendered deck table by the linked pages' types (decklist-card-index.json)."""
    global _IDX
    if idx is None:
        if _IDX is None:
            from decklist_card_index import CardIndex
            _IDX = CardIndex.load()
        idx = _IDX
    new, changes, _notes = fix(table, idx)
    for c in changes:
        print("REGROUP", c)
    return new


def _header(block: list[str]) -> str | None:
    m = do.TYPE_HEADER_RX.match(block[0]) if block else None
    return m.group(1).strip() if m else None


def check(text: str, idx) -> list[Issue]:
    lines = text.split("\n")
    t = _table(lines)
    if not t:
        return []
    out: list[Issue] = []
    hs = [_header(b) for b in t.blocks]
    if not do.headings_in_order(hs):
        out.append(Issue("HEADING-ORDER", "", " > ".join(h for h in hs if h), "", None))
    for b in t.blocks:
        h = _header(b)
        if h is None:
            continue
        ch = canon_heading(h)
        cards = [c for k, l in enumerate(b[1:], 1) if (c := parse_card(k, l))]
        if ch and ch != h:
            out.append(Issue("TYPE-HEADING", h, "", "", ch))
        typed = 0
        for c in cards:
            want = _type(idx, c.dest)
            if not want:
                continue
            typed += 1
            if want == ch:
                continue
            if ch and {want, ch} in VERSION_PAIRS:
                out.append(Issue("VERSION-PAIR", h, c.text, c.dest, want))
            else:
                out.append(Issue("TYPE-HEADING", h, c.text, c.dest, want))
        if ch is None and cards and not typed:
            out.append(Issue("UNTYPED-GROUP", h, cards[0].text, "", None))
    return out


def _sort_key(name: str) -> str:
    return re.sub(r"^[^A-Za-z0-9]+", "", name or "").casefold()


def _card_rows(block: list[str]) -> list[int]:
    return [k for k in range(1, len(block)) if block[k].strip() and parse_card(k, block[k])]


def _visible(line: str) -> str:
    c = parse_card(0, line)
    return c.visible if c else line


def _insert_sorted(block: list[str], line: str) -> None:
    """Add a card line to a group: in name order when the group's lines are in name order, else at the end."""
    rows = _card_rows(block)
    names = [_sort_key(_visible(block[k])) for k in rows]
    if not rows:
        block.insert(1, line)
        return
    pos = rows[-1] + 1
    if names == sorted(names):
        key = _sort_key(_visible(line))
        for k, n in zip(rows, names):
            if key < n:
                pos = k
                break
    block.insert(pos, line)


def fix(text: str, idx) -> tuple[str, list[str], list[str]]:
    """Regroup the deck table so every linked card sits under its page's type. Returns (text, changes, notes)."""
    lines = text.split("\n")
    t = _table(lines)
    if not t:
        return text, [], []
    left = [list(b) for b in t.blocks[:t.cut]]
    right = [list(b) for b in t.blocks[t.cut:]]
    cols = [left, right]
    changes: list[str] = []
    notes: list[str] = []
    spaced = any(b and not b[-1].strip() for b in t.blocks[:-1])

    def find(typ: str):
        for ci, col in enumerate(cols):
            for bi, b in enumerate(col):
                if canon_heading(_header(b) or "") == typ:
                    return ci, bi
        return None

    # 1. headings misspelled as a type ("Admiral'S Order", "Characters"): respell
    for col in cols:
        for b in col:
            h = _header(b)
            ch = canon_heading(h or "")
            if h and ch and ch != h and find(ch) == (cols.index(col), col.index(b)):
                b[0] = b[0].replace(f"'''{h}'''", f"'''{ch}'''", 1)
                changes.append(f"heading '{h}' -> '{ch}'")

    # 2. collect moves
    moves: list[tuple[int, int, int, str]] = []      # (col, block, row, type)
    for ci, col in enumerate(cols):
        for bi, b in enumerate(col):
            h = _header(b)
            if h is None:
                continue
            ch = canon_heading(h)
            for k in _card_rows(b):
                c = parse_card(k, b[k])
                want = _type(idx, c.dest)
                if not want:
                    if c.dest and ch is None:
                        notes.append(f"not a card page: {c.dest} (under '{h}')")
                    continue
                if want == ch:
                    continue
                if ch and {want, ch} in VERSION_PAIRS:
                    notes.append(f"version check: {c.dest} is a {want} page under '{h}' (left alone)")
                    continue
                moves.append((ci, bi, k, want))
    if not moves and not changes:
        new, status = order(text, idx)
        return new, (["headings in standard order; columns re-cut"] if status == "ordered" else []), notes

    # 3. a whole group going to one type that has no group yet: rename the heading in place (keeps its place)
    by_block: dict[tuple[int, int], list[tuple[int, str]]] = {}
    for ci, bi, k, want in moves:
        by_block.setdefault((ci, bi), []).append((k, want))
    renamed: set[tuple[int, int]] = set()
    for (ci, bi), rows in by_block.items():
        b = cols[ci][bi]
        wants = {w for _k, w in rows}
        if len(rows) == len(_card_rows(b)) and len(wants) == 1:
            want = wants.pop()
            if find(want) is None and _rename_keeps_order(cols, ci, bi, want):
                h = _header(b)
                b[0] = b[0].replace(f"'''{h}'''", f"'''{want}'''", 1)
                renamed.add((ci, bi))
                for k, _w in rows:
                    c = parse_card(k, b[k])
                    changes.append(f"{c.visible}: '{h}' -> '{want}'")
    moves = [m for m in moves if (m[0], m[1]) not in renamed]

    # 4. lift the remaining lines out (bottom-up so row numbers stay valid), then place them
    lifted: list[tuple[int, int, str, str, str]] = []   # (col, block, line, type, old heading)
    for ci, bi, k, want in sorted(moves, key=lambda m: (m[0], m[1], -m[2])):
        b = cols[ci][bi]
        lifted.append((ci, bi, b.pop(k), want, _header(b)))
    for ci, bi, line, want, old in reversed(lifted):
        where = find(want)
        if where is None:
            nb = [f"'''{want}'''"] + ([""] if spaced else [])
            ci2, pos = _new_block_position(cols, ci, bi, want)
            cols[ci2].insert(pos, nb)
            where = (ci2, pos)
        _insert_sorted(cols[where[0]][where[1]], line)
        changes.append(f"{_visible(line)}: '{old}' -> '{want}'")

    # 5. drop emptied groups (no card or text line left under the heading)
    for col in cols:
        for b in list(col):
            if _header(b) is not None and not any(l.strip() for l in b[1:]):
                col.remove(b)
                changes.append(f"empty heading '{_header(b)}' removed")

    def emit(col: list[list[str]], old: list[str]) -> list[str]:
        out: list[str] = []
        for n, b in enumerate(col):
            b = list(b)
            while b and not b[-1].strip():
                b.pop()
            if n and spaced:
                out.append("")
            out += b
        return out + [""] * _trailing_blank(old)
    new = (lines[:t.start] + emit(cols[0], lines[t.start:t.mid]) + [lines[t.mid]]
           + emit(cols[1], lines[t.mid + 1:t.end]) + lines[t.end:])
    r = _region(new) or (0, len(new))
    new, status = do.order_table(new, r[0], r[1], _line_type(idx))
    if status == "ordered":
        changes.append("headings in standard order; columns re-cut")
    else:
        cb = do.column_balance(new, r[0], r[1])
        if cb and cb["unbalanced"]:
            new, moved = do.rebalance_table(new, r[0], r[1])
            if moved:
                changes.append("columns re-cut")
    return "\n".join(new), changes, notes


def _trailing_blank(col: list[str]) -> int:
    n = 0
    for l in reversed(col):
        if l.strip():
            break
        n += 1
    return n


def _rename_keeps_order(cols, ci: int, bi: int, want: str) -> bool:
    """Renaming a group in place is always fine: fix() puts the groups in the standard order afterwards."""
    return True


def _new_block_position(cols, ci: int, bi: int, want: str) -> tuple[int, int]:
    """Where a new group goes: its place in the standard order (Objective, then A-Z); fix() re-sorts anyway."""
    k = do.heading_order_key(want)
    for c, col in enumerate(cols):
        for i, b in enumerate(col):
            h = _header(b)
            if h is not None and k < do.heading_order_key(h):
                return c, i
    c = len(cols) - 1 if cols[-1] else 0
    return c, len(cols[c])


# ------------------------------------------------------------------------------------------ labels (work#1527 AC3)
# A card line shows the card's game title (the card page's |title=, without uniqueness dots and italics). Fixed here
# only where the shown name is that title apart from letter case, a page-title qualifier ("Tatooine (Light)
# (Premiere)") or '*' for '•'; every other difference ((V) / (AI) shown for another version, a subtitle left out) is
# listed, because it can mean the line links the wrong version.
def clean_title(t: str) -> str:
    t = (t or "").replace("•", "").replace("<>", "").replace("’", "'").replace("''", "")
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _shown_key(s: str) -> str:
    return clean_title(s.replace("*", ""))


def label_fix(visible: str, dest: str, printed: str | None) -> tuple[str | None, str]:
    """(new label or None, kind). kind: ok | case | qualifier | star | list-v | list-ai | list-other."""
    if not printed:
        return None, "ok"
    want_full = clean_title(printed)
    fronts = [want_full] + ([want_full.split(" / ")[0]] if " / " in want_full else [])
    v = clean_title(visible)
    if v in fronts:
        return None, "ok"
    for w in fronts:
        if _shown_key(visible) == w:
            return w, "star"
        if v.casefold() == w.casefold():
            return w, "case"
    base, gone = visible.strip(), []
    while (m := re.search(r"\s*\(([^()]*)\)$", base)) and m.group(1) != "V":
        gone.append(m.group(1))
        base = base[: m.start()]
    if any(g in ("AI", "ALT") for g in gone):
        return None, "list-ai"
    if gone:
        for w in fronts:
            if clean_title(base).casefold() == w.casefold():
                return w, "qualifier"
    if ("(V)" in v) != ("(V)" in want_full):
        return None, "list-v"
    if "(AI)" in v:
        return None, "list-ai"
    return None, "list-other"


def set_label(line: str, new_label: str) -> str:
    """Rewrite only the shown name of the line's first card link."""
    c = parse_card(0, line)
    if not c or not c.link:
        return line
    m = c.link
    if m.re.pattern.startswith(r"\{\{CardLink"):
        img = m.group(2)
        rep = "{{CardLink|" + m.group(1) + "|" + img + ("" if new_label == m.group(1).strip() else "|label=" + new_label) + "}}"
    else:
        rep = "[[" + m.group(1) + ("" if new_label == m.group(1).strip() else "|" + new_label) + "]]"
    return line[:m.start()] + rep + line[m.end():]


def fix_labels(text: str, idx, printed: dict) -> tuple[str, list[str], list[tuple[str, str, str, str]]]:
    """Fix shown names in the Decklist section (deck table and Outside the deck). Returns (text, changes, listed)
    where listed rows are (kind, shown, dest, game title)."""
    from decklist_outside_migrate import parse_page
    lines = text.split("\n")
    pg = parse_page(text)
    if pg.rs < 0:
        return text, [], []
    changes, listed = [], []
    for k in range(pg.rs, pg.re_):
        c = parse_card(k, lines[k])
        if not c or not c.dest or not c.link or not idx.info(c.dest):
            continue
        if c.link.re.pattern.startswith(r"\{\{CardLink"):
            shown = (c.link.group(3) or c.link.group(1)).strip()       # CardLink shows {{{label|{{{1}}}}}}
        else:
            shown = (c.link.group(2) or c.link.group(1)).strip()
        new, kind = label_fix(shown, c.dest, printed.get(idx.target(c.dest)))
        if new:
            lines[k] = set_label(lines[k], new)
            changes.append(f"label '{shown}' -> '{new}'")
        elif kind.startswith("list"):
            listed.append((kind, shown, c.dest, printed.get(idx.target(c.dest)) or ""))
    return "\n".join(lines), changes, listed
