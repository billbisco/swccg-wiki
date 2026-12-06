#!/usr/bin/env python3
"""Move a decklist page to the "Outside the deck" format (swccg-guild/work#1487, #1415 decisions A and C).

Input: a deck page's wikitext (plus the PC scan transcription when the page has one). Output: the new wikitext
and a report of what changed. Everything else on the page stays byte-identical. Deterministic and idempotent:
migrate(migrate(x)) == migrate(x).

Handles:
  * the in-table '''Defensive Shield''' type block (and Defensive Shields / Defensive shield /
    Outside deck (Defensive Shields) headers);
  * the DeckTech `== Defensive Shields ==` section (its stock "posted as Defensive Shields outside the 60" line
    is replaced by the block's intro; other prose is kept after the lists);
  * other outside groups: Outside deck (...), Additional cards, Hidden Fortress, and the numbered
    `=== Reserve Deck ===` / `=== Defensive Shields ===` / `=== Additional cards ===` sheet layout;
  * non-shield cards in those groups: Under the Starting Effect or Other cards outside the deck, by the card's
    own text and the era (decklist_outside.classify);
  * "case 4": under-effect cards (There'll Be Hell To Pay ...) sitting in the main sections where removing them
    makes the Deck part exactly 60. They move only when the scan transcription shows them in the sheet's
    Defensive Shields box; otherwise the report marks the page "needs scan check" and the page is left as is;
  * shield lines linked to a same-name non-shield page are relinked to the Defensive Shield page when exactly
    one shield page matches (swccg-card-identity: never guess a version);
  * the inline note ''(listed in the sheet's Defensive Shields box)'' where the sheet's box and the placement
    differ.

Usage:
  decklist_outside_migrate.py PAGE.wiki --title "Page title" [--out NEW.wiki] [--report r.json]
  decklist_outside_migrate.py --batch samples.json --outdir DIR      # {title: {"text": ...}} -> diffs + report
Options: --index decklist-card-index.json, --online (resolve unknown link targets through the API),
         --shield-table T.tsv (#1489 dated shield-legality table, for "all shields" sheets).
         --layout compact (#1493): re-render existing Outside the deck blocks in the compact multi-column layout
         (default: each block keeps its layout; new blocks use decklist_outside.LAYOUT);
         --rebalance: re-cut the deck table's columns at the most even single cut (done anyway when a run
         removes lines from the table).
"""
from __future__ import annotations

import argparse
import difflib
import glob
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import decklist_outside as do  # noqa: E402
from decklist_card_index import CardIndex  # noqa: E402

REGION_RX = re.compile(r"^==\s*Deck ?list\s*==\s*$", re.I)
LEVEL2_RX = re.compile(r"^==(?!=)\s*(.*?)\s*==\s*$")
LEVEL3UP_RX = re.compile(r"^={1,3}(?!=)\s*(.*?)\s*={1,3}\s*$")
HEADING_RX = re.compile(r"^(={3,6})\s*(.+?)\s*\1\s*$")
BOLD_RX = re.compile(r"^'''(?!')(.+?)'''\s*$")
CARD_RX = re.compile(r"^([*#]+)\s*(?:(\d+)\s*[x×]\s+)?(.*)$")
CARDLINK_RX = re.compile(r"\{\{CardLink\|([^|}]+)\|([^|}]*)(?:\|label=([^}]*))?\}\}")
WIKILINK_RX = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]")
STOCK_NOTE_RX = re.compile(r"^These cards were posted as Defensive Shields outside the 60\. They do not count toward the 60\.\s*$")
SCAN_REF_RX = re.compile(r"Pages? (\d+)\D[^\[\n]*\[\[:File:([^\]|]+?\.pdf)\]\]")


# ------------------------------------------------------------------------------------------ card lines
@dataclass
class CardLine:
    idx: int
    text: str
    marker: str
    qty: int
    dest: str
    visible: str
    link: re.Match | None


def parse_card(idx: int, text: str) -> CardLine | None:
    m = CARD_RX.match(text)
    if not m:
        return None
    marker, q, rest = m.group(1), m.group(2), m.group(3)
    qty = int(q) if q else 1
    cm = CARDLINK_RX.search(text, m.start(3))
    wm = WIKILINK_RX.search(text, m.start(3))
    link = cm if cm and (not wm or cm.start() <= wm.start()) else wm
    if link is cm and cm:
        dest, visible = cm.group(1).strip(), (cm.group(3) or "").strip() or do.base_title(cm.group(1).strip())
    elif link is not None:
        dest, visible = link.group(1).strip(), (link.group(2) or "").strip() or link.group(1).strip()
    else:
        txt = re.sub(r"''\([^()]*\)''\s*$", "", rest).strip()
        dest, visible = "", txt
    return CardLine(idx, text, marker, qty, dest, visible, link)


def deck_qty(cl: CardLine) -> int:
    return cl.qty


# ------------------------------------------------------------------------------------------ page parse
@dataclass
class Group:
    kind: str | None
    header: str
    start: int              # header line
    end: int                # last line (inclusive)
    cards: list[int] = field(default_factory=list)
    prose: list[int] = field(default_factory=list)
    level2: bool = False


@dataclass
class Page:
    lines: list[str]
    rs: int = -1            # region heading line
    re_: int = -1           # first line after region
    groups: list[Group] = field(default_factory=list)
    block: tuple[int, int] | None = None      # existing Outside the deck block (start, end inclusive)
    table: tuple[int, int] | None = None      # deck table {| .. |}
    loose: list[int] = field(default_factory=list)   # card lines in region outside any group


def parse_page(text: str) -> Page:
    lines = text.split("\n")
    pg = Page(lines)
    for i, l in enumerate(lines):
        if REGION_RX.match(l):
            pg.rs = i
            break
    if pg.rs < 0:
        return pg
    pg.re_ = len(lines)
    for i in range(pg.rs + 1, len(lines)):
        if LEVEL2_RX.match(lines[i]):
            pg.re_ = i
            break
    i = pg.rs + 1
    depth = 0
    while i < pg.re_:
        l = lines[i]
        if l.startswith("{|"):
            depth += 1
            if depth == 1 and pg.table is None:
                pg.table = (i, -1)
        elif l.startswith("|}"):
            depth -= 1
            if depth == 0 and pg.table and pg.table[1] < 0:
                pg.table = (pg.table[0], i)
        hm = HEADING_RX.match(l)
        if hm and do.OUTSIDE_HEADING_RX.match(l):
            j = i + 1
            while j < pg.re_ and not LEVEL3UP_RX.match(lines[j]):
                j += 1
            end = j - 1
            while end > i and not lines[end].strip():
                end -= 1
            pg.block = (i, end)
            i = j
            continue
        bm = BOLD_RX.match(l)
        if hm or bm:
            header = (hm.group(2) if hm else bm.group(1)).strip()
            g = Group(do.group_kind(header), header, i, i)
            j = i + 1
            if hm:
                while j < pg.re_ and not lines[j].strip() and j + 1 < pg.re_ and CARD_RX.match(lines[j + 1] or ""):
                    j += 1
            while j < pg.re_ and CARD_RX.match(lines[j]):
                g.cards.append(j)
                j += 1
            g.end = j - 1
            pg.groups.append(g)
            i = j
            continue
        if CARD_RX.match(l):
            pg.loose.append(i)
        i += 1
    # level-2 outside sections (DeckTech `== Defensive Shields ==`) after the region
    i = pg.re_
    while i < len(lines):
        m = LEVEL2_RX.match(lines[i])
        if m and do.group_kind(m.group(1)):
            j = i + 1
            while j < len(lines) and not LEVEL2_RX.match(lines[j]):
                j += 1
            g = Group(do.group_kind(m.group(1)), m.group(1), i, j - 1, level2=True)
            for k in range(i + 1, j):
                if CARD_RX.match(lines[k]):
                    g.cards.append(k)
                elif lines[k].strip() and not lines[k].startswith(("[[Category:", "{{#if")):
                    g.prose.append(k)
            pg.groups.append(g)
            i = j
            continue
        i += 1
    return pg


def deck_lines(pg: Page, exclude: set[int] = frozenset()) -> list[CardLine]:
    out = []
    for g in pg.groups:
        if g.kind is None and not g.level2:
            out += [c for c in (parse_card(k, pg.lines[k]) for k in g.cards if k not in exclude) if c]
    out += [c for c in (parse_card(k, pg.lines[k]) for k in pg.loose if k not in exclude) if c]
    return out


# ------------------------------------------------------------------------------------------ page facts
def page_side(text: str, title: str) -> str:
    m = re.search(r"'''Side:'''\s*\[\[(?:[^\]|]*\|)?(Light|Dark)", text)
    if m:
        return m.group(1)
    t = f" {title} "
    if " DS " in t or " Dark " in t:
        return "Dark"
    if " LS " in t or " Light " in t:
        return "Light"
    d, l = len(re.findall(r"-D-", text)), len(re.findall(r"-L-", text))
    return "Dark" if d > l else "Light" if l > d else ""


_SCAN: dict | None = None


def scan_index() -> dict:
    """(pdf file name, page) -> (transcription JSON path, ISO event date) for the PC sheet scan pipelines."""
    global _SCAN
    if _SCAN is not None:
        return _SCAN
    _SCAN = {}
    for base in ("pc-pdf-0709", "pc-pdf-old"):
        events: dict = {}
        for ev in sorted(glob.glob(str(HERE / base / "events*.json"))):
            try:
                events.update(json.loads(Path(ev).read_text(encoding="utf-8")))
            except Exception:  # noqa: BLE001
                continue
        for f in sorted(glob.glob(str(HERE / base / "out" / "G*" / "*.json"))):
            try:
                d = json.loads(Path(f).read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            ev = events.get(d.get("pdf", ""))
            if not ev or not ev.get("pdf_file"):
                continue
            for p in d.get("pages") or []:
                _SCAN.setdefault((ev["pdf_file"], int(p)), (f, ev.get("iso", "")))
    return _SCAN


def find_scan(text: str) -> tuple[dict | None, str]:
    m = SCAN_REF_RX.search(text)
    if not m:
        return None, ""
    hit = scan_index().get((m.group(2).strip(), int(m.group(1))))
    if not hit:
        return None, ""
    return json.loads(Path(hit[0]).read_text(encoding="utf-8")), hit[1]


def page_date(text: str, title: str, scan_iso: str) -> tuple[str, list[str]]:
    if scan_iso:
        return scan_iso, []
    m = re.search(r"'''Date:'''\s*(\d{4})-(\d\d)-(\d\d)", text)
    if m:
        return "-".join(m.groups()), []
    m = re.match(r"(\d{4})\b", title) or re.search(r"\[\[Category:(\d{4})\]\]", text)
    if m:
        return f"{m.group(1)}-07-01", ["date: year only"]
    return "", ["date: unknown"]


def page_source(text: str) -> str:
    if SCAN_REF_RX.search(text) or re.search(r"^== Scan ==", text, re.M):
        return "sheet"
    if re.search(r"^== Original post ==|decktech", text, re.M | re.I):
        return "post"
    return "gemp"


# Bill 2026-12-05 (swccg-guild/work#1492): from 16 Nov 2016 the PC decklist form has no Defensive Shields box, so on
# a PC web list or a forum list a shield-titled card listed with the deck is the main-deck Effect ("if a card is in the
# maindeck it's the Effect version as opposed to the Defensive shield version"). GEMP exports keep their placement:
# there <cardOutsideDeck> is real. PC sheet scans keep the sheet's boxes.
GEMP_SOURCE_RX = re.compile(r"(?i)\bGEMP (deck )?files?\b|\bGEMP (deck )?(export|share|replay)|replayId=|cardOutsideDeck"
                            r"|\.zip\b|This deck is the file")
SHIELD_TYPE_BLOCK_RX = re.compile(r"(?i)^def(ensive)?\.? shields?$")


def sources_text(text: str) -> str:
    """The page's Sources section plus any Deck info Source line."""
    m = re.search(r"^==\s*Sources?\s*==\s*$(.*?)(?=^==[^=]|\Z)", text, re.M | re.S)
    out = m.group(1) if m else ""
    return out + "\n" + "\n".join(l for l in text.split("\n") if l.startswith("* '''Source:'''"))


def shields_are_effects(text: str, date: str, source: str | None = None) -> bool:
    """True when shield-titled cards listed with the deck are main-deck Effects (post-16-Nov-2016 non-GEMP list)."""
    if not date or date < do.UNLIMITED_DATE:
        return False
    if (source or page_source(text)) == "sheet":
        return False
    return not GEMP_SOURCE_RX.search(sources_text(text))


def is_shield_type_block(g: "Group") -> bool:
    """An in-table Defensive Shield(s) type block (not an "Outside deck (...)" group or a level-2 section)."""
    return g.kind == do.GROUP_SHIELDS and not g.level2 and bool(SHIELD_TYPE_BLOCK_RX.match(g.header.strip("' ").strip()))


# ------------------------------------------------------------------------------------------ relinking
class ShieldFinder:
    def __init__(self, index: CardIndex):
        self.index = index
        self.by_name: dict[tuple[str, str], list[str]] = {}
        for t, v in index.cards.items():
            if v.get("type") == "Defensive Shield" and v.get("printed"):
                self.by_name.setdefault((v.get("side", ""), do.norm(v["printed"])), []).append(t)

    def candidates(self, visible: str, side: str) -> list[str]:
        name = do.base_title(visible) if "(V)" not in visible else visible.split(" (V)")[0] + " (V)"
        sides = [side] if side else ["Light", "Dark"]
        out = []
        for s in sides:
            out += self.by_name.get((s, do.norm(name)), [])
        plain = [t for t in out if not re.search(r"\(Errata|\(PC |\(Remastered|\(Premium\)", t)]
        if "(V)" not in visible:
            plain = [t for t in plain if "(V)" not in t]
        return sorted(plain or out)


def relink(cl: CardLine, side: str, finder: ShieldFinder, flags: list[str]) -> tuple[str, bool]:
    """(line, is_shield). Relinks a shield line whose link points at a same-name non-shield page."""
    idx = finder.index
    if cl.dest and idx.is_shield(cl.dest):
        return cl.text, True
    cands = finder.candidates(cl.visible, side)
    if "(V)" in cl.visible or "(V)" in cl.dest:
        if cands and cl.dest:
            flags.append(f"not relinked ((V) version depends on the era): {cl.dest}")
        return cl.text, bool(cands)     # a (V) card's version depends on the era: never relinked here
    if not cands:
        return cl.text, False
    if len(cands) > 1 or not cl.link:
        if cl.link:
            flags.append(f"relink ambiguous: {cl.visible} -> {' | '.join(cands[:4])}")
        return cl.text, True
    tgt = cands[0]
    info = idx.cards[tgt]
    printed = info.get("printed") or do.base_title(tgt)
    label = printed if do.norm(printed) == do.norm(do.base_title(cl.visible) if "(V)" not in cl.visible else cl.visible) else cl.visible
    if cl.link.re is CARDLINK_RX:
        img = info.get("image") or cl.link.group(2)
        new = f"{{{{CardLink|{tgt}|{img}|label={label}}}}}" if label != tgt else f"{{{{CardLink|{tgt}|{img}}}}}"
    else:
        new = f"[[{tgt}|{label}]]" if label != tgt else f"[[{tgt}]]"
    line = cl.text[: cl.link.start()] + new + cl.text[cl.link.end():]
    flags.append(f"relinked: {cl.dest or cl.visible} -> {tgt}")
    return line, True


# ------------------------------------------------------------------------------------------ transform
@dataclass
class Result:
    text: str
    changed: bool
    changes: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    talk: list[str] = field(default_factory=list)
    deck_before: int = 0
    deck_after: int = 0


def _parse_block(pg: Page) -> tuple[list[do.OutsideEntry], list[str]]:
    """Existing Outside the deck block (classic or compact layout) -> entries + prose."""
    s, e = pg.block
    return do.parse_outside_block(pg.lines[s + 1: e + 1])


def migrate(text: str, title: str, index: CardIndex, online: bool = False, scan: dict | None = None,
            scan_iso: str | None = None, layout: str | None = None, rebalance: bool = False) -> Result:
    """layout: "classic" | "compact" | None. None keeps an existing block's layout (new blocks: do.LAYOUT);
    a layout given explicitly re-renders an existing block in it (#1493 compact rollout).
    The deck table is re-cut for even columns whenever this run removes lines from it (#1493: the #1488 run left
    tables like Character | everything else), and also with rebalance=True."""
    pg = parse_page(text)
    res = Result(text, False)
    if pg.rs < 0:
        res.flags.append("no Decklist section")
        return res
    lines = pg.lines
    if scan is None and scan_iso is None:
        scan, scan_iso = find_scan(text)
    side = page_side(text, title)
    date, dflags = page_date(text, title, scan_iso or "")
    res.flags += dflags
    source = page_source(text)
    finder = ShieldFinder(index)
    outside = [g for g in pg.groups if g.kind]
    if online:
        index.resolve_online([c.dest for g in outside for k in g.cards
                              if (c := parse_card(k, lines[k])) and c.dest])

    deck = deck_lines(pg)
    deck_n = sum(c.qty for c in deck)
    res.deck_before = deck_n
    ctx = do.DeckContext(date or "9999-12-31", side, [c.visible for c in deck], source)

    # decision C guard: shields that make the 60 exactly were in the deck
    shield_in_table = sum(parse_card(k, lines[k]).qty for g in outside if g.kind == do.GROUP_SHIELDS and not g.level2
                          for k in g.cards)
    if outside and deck_n != 60 and deck_n + shield_in_table == 60 and not pg.block:
        res.flags.append(f"shields may be in the 60: deck part {deck_n} + shield block {shield_in_table} = 60; left as is")
        outside = [g for g in outside if g.kind != do.GROUP_SHIELDS]
    # Bill 5 Dec 2026 (work#1492): on a post-16-Nov-2016 PC web or forum list the shield-titled cards are main-deck
    # Effects. Never move them out of the deck (and so never relink them to the Defensive Shield page).
    if shields_are_effects(text, date, source):
        kept = [g for g in outside if is_shield_type_block(g)]
        if kept:
            res.flags.append("post-2016 non-GEMP list: " + ", ".join(f"'{g.header}'" for g in kept) + " cards are "
                             "main-deck Effects (Bill 5 Dec, work#1492); left in the deck: merge into Effect and link "
                             "the Effect versions")
            outside = [g for g in outside if not is_shield_type_block(g)]

    delete: set[int] = set()
    replace: dict[int, str] = {}     # (kept for line-level edits; the block itself is re-rendered)
    new_entries: list[do.OutsideEntry] = []
    prose: list[str] = []
    for g in outside:
        if g.kind == do.GROUP_FORTRESS:
            types = [index.type_of(c.dest) for k in g.cards if (c := parse_card(k, lines[k]))]
            if any(t != "Location" for t in types):
                res.flags.append(f"left as is: '{g.header}' box holds non-system cards (needs scan check)")
                res.talk.append(f"The {g.header} group lists cards that are not systems; kept as on the sheet.")
                continue
        for k in g.cards:
            cl = parse_card(k, lines[k])
            if do.ALL_SHIELDS_RX.search(cl.visible) and not cl.link:
                pool = do.shield_pool(side, ctx.fmt, date) if date >= do.UNLIMITED_DATE else None
                if pool:
                    new_entries += [do.OutsideEntry(f"{cl.marker} {p}", "under_se") for p in pool]
                    res.changes.append(f"all shields -> {len(pool)} legal shields (#1489 table)")
                else:
                    new_entries.append(do.OutsideEntry(cl.text, "under_se"))
                    res.flags.append("all shields: needs the #1489 shield-legality list" if date >= do.UNLIMITED_DATE
                                     else "all shields: exceeded the Starting Effect's limit at the time (Bill decision B)")
                continue
            line, is_shield = relink(cl, side, finder, res.changes)
            ctype = index.type_of(cl.dest) if cl.dest else None
            pl = do.classify(cl.visible, ctype, is_shield, ctx, g.kind)
            res.flags += [f"{f} [{cl.visible}]" if not f.endswith("]") else f for f in pl.flags]
            if any(f.startswith("unclear") for f in pl.flags):
                res.talk.append(f"{cl.visible}: listed in the {g.header} group; where it went is unclear for "
                                f"{date or 'this event'}. Kept outside the deck as on the source.")
            new_entries.append(do.OutsideEntry(do.with_note(line, pl.note), pl.where, pl.sublabel))
            if not is_shield:
                res.changes.append(f"{g.header} -> {pl.where}{' / ' + pl.sublabel if pl.sublabel else ''}: {cl.visible}")
        for k in g.prose:
            if not STOCK_NOTE_RX.match(lines[k]):
                prose.append(lines[k])
        res.changes.append(f"moved group '{g.header}' ({len(g.cards)} lines){' [level-2 section]' if g.level2 else ''}")
        delete.update(range(g.start, g.end + 1))

    # case 4: under-effect cards in the main sections
    cands = [c for c in deck if do._in(c.visible, do.UNDER_SE_CANDIDATES)]
    cqty = sum(c.qty for c in cands)
    if cands and "2001-10-31" <= ctx.date < do.UNLIMITED_DATE and deck_n - cqty == 60:
        proven = _scan_proves(cands, scan) if scan else None
        if proven:
            for c in cands:
                delete.add(c.idx)
                pl = do.classify(c.visible, index.type_of(c.dest) if c.dest else None, False, ctx, do.GROUP_SHIELDS)
                if pl.flags:
                    res.flags += [f"{f} [{c.visible}]" for f in pl.flags]
                    res.talk.append(f"{c.visible}: the scan lists it in the Defensive Shields box, but the Starting "
                                    f"Effect in force took shields only; kept outside the deck as on the sheet.")
                note = ""  # Bill 6 Dec 2026: no "listed in the sheet's ... box" notes
                new_entries.append(do.OutsideEntry(do.with_note(c.text, note), pl.where, pl.sublabel))
                res.changes.append(f"case 4 (scan-proven) -> {pl.where}: {c.qty}x {c.visible}")
        else:
            res.flags.append("needs scan check: " + "; ".join(f"{c.qty}x {c.visible}" for c in cands)
                             + f" (Deck part {deck_n}; {deck_n - cqty} without them)")

    if scan and scan.get("shields"):
        order = {}
        for x in scan["shields"]:
            for k in (do.norm(x.get("card", "") + (" (V)" if x.get("v") else "")), do.norm(x.get("card", ""))):
                order.setdefault(k, x.get("n", 99))

        def pos(e: do.OutsideEntry) -> int:
            c = parse_card(0, e.line)
            v = re.sub(r"\s*''\([^()]*\)''\s*$", "", c.visible) if c else ""
            return order.get(do.norm(v), order.get(do.norm(do.base_title(v)), 99)) if c else 99
        new_entries = sorted(new_entries, key=pos)

    # existing block
    existing: list[do.OutsideEntry] = []
    cur_layout = do.block_layout(lines[pg.block[0]]) if pg.block else None
    target = layout or cur_layout or do.LAYOUT
    deck_names = [c.dest or c.visible for c in deck_lines(pg, delete)]
    rerender = False
    if pg.block:
        existing, oldprose = _parse_block(pg)
        relinked = False
        for e in existing:
            cl = parse_card(0, e.line)
            if cl and cl.link:
                nl, _ = relink(cl, side, finder, res.changes)
                relinked |= nl != e.line
                e.line = nl
        cur = lines[pg.block[0]: pg.block[1] + 1]
        want = do.render_outside_block(existing + new_entries, oldprose + prose, deck_names, target)
        # no layout asked and nothing new: leave the block's bytes alone unless a link was fixed
        rerender = want != cur and (bool(new_entries) or relinked or layout is not None)
        if rerender:
            prose = oldprose + prose
            delete.update(range(pg.block[0], pg.block[1] + 1))
            if target != cur_layout:
                res.changes.append(f"Outside the deck block: {cur_layout} -> {target} layout")

    table_rows = set(range(pg.table[0], pg.table[1] + 1)) if pg.table and pg.table[1] >= 0 else set()
    if not new_entries and not rerender and not table_rows & delete:
        if rebalance:
            new_lines, did = do.rebalance_table(lines, pg.rs, pg.re_)
            if did:
                res.changes.append("table columns re-cut (even line counts)")
                res.text, res.changed = "\n".join(new_lines), True
        res.deck_after = deck_n
        return res

    # groups emptied by case-4 moves lose their header
    for g in pg.groups:
        if g.kind is None and g.cards and all(k in delete for k in g.cards):
            delete.update(range(g.start, g.end + 1))

    # blank-line tidy for each deleted run
    extra: set[int] = set()
    runs = _runs(sorted(delete))
    for a, b in runs:
        nxt = b + 1
        if nxt < len(lines) and not lines[nxt].strip():
            while nxt < len(lines) and not lines[nxt].strip() and nxt < pg.re_:
                extra.add(nxt)
                nxt += 1
        elif a - 1 > pg.rs and not lines[a - 1].strip():
            p = a - 1
            while p > pg.rs and not lines[p].strip():
                extra.add(p)
                p -= 1
    delete |= extra

    if pg.block:
        anchor = pg.block[0]
    elif pg.table and pg.table[1] >= 0:
        anchor = pg.table[1] + 1
    elif runs:
        anchor = runs[0][0]
    else:
        anchor = pg.re_
        while anchor - 1 > pg.rs and not lines[anchor - 1].strip():
            anchor -= 1
    block = do.render_outside_block(existing + new_entries, prose, deck_names, target)

    out: list[str] = []
    for i, l in enumerate(lines):
        if i == anchor and block:
            _emit_block(out, block, lines, i, delete)
        if i in delete:
            continue
        out.append(replace.get(i, l))
    if anchor >= len(lines) and block:
        _emit_block(out, block, lines, len(lines), delete)
    if rebalance or table_rows & delete:
        out, did = do.rebalance_table(out)
        if did:
            res.changes.append("table columns re-cut (even line counts)")
    new = "\n".join(out)
    res.text = new
    res.changed = new != text
    res.deck_after = sum(c.qty for c in deck_lines(parse_page(new)))
    return res


def _emit_block(out: list[str], block: list[str], lines: list[str], i: int, delete: set[int]) -> None:
    if out and out[-1].strip():
        out.append("")
    out += block
    j = i
    while j < len(lines) and j in delete:
        j += 1
    if j < len(lines) and lines[j].strip():
        out.append("")


def _runs(idx: list[int]) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    for i in idx:
        if runs and i == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], i)
        else:
            runs.append((i, i))
    return runs


def _scan_proves(cands: list[CardLine], scan: dict) -> bool:
    """True when every candidate's copies are in the scan's Defensive Shields box and not on lines 1-60."""
    def key(x: dict) -> str:
        return do.norm(x.get("card", "") + (" (V)" if x.get("v") else ""))
    box: dict[str, int] = {}
    for x in scan.get("shields") or []:
        box[key(x)] = box.get(key(x), 0) + 1
    main: dict[str, int] = {}
    for x in scan.get("lines") or []:
        main[key(x)] = main.get(key(x), 0) + 1
    need: dict[str, int] = {}
    for c in cands:
        need[do.norm(c.visible)] = need.get(do.norm(c.visible), 0) + c.qty
    return all(box.get(k, 0) >= n and main.get(k, 0) == 0 for k, n in need.items())


# ------------------------------------------------------------------------------------------ CLI
def unified(a: str, b: str, title: str) -> str:
    return "".join(difflib.unified_diff(a.splitlines(True), b.splitlines(True), f"a/{title}", f"b/{title}", n=2))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page", nargs="?")
    ap.add_argument("--title")
    ap.add_argument("--out")
    ap.add_argument("--report")
    ap.add_argument("--batch")
    ap.add_argument("--outdir")
    ap.add_argument("--index", default=str(HERE / "decklist-card-index.json"))
    ap.add_argument("--online", action="store_true")
    ap.add_argument("--shield-table")
    ap.add_argument("--layout", choices=["classic", "compact"],
                    help="re-render existing Outside the deck blocks in this layout (#1493); default keeps each block's")
    ap.add_argument("--rebalance", action="store_true",
                    help="re-cut the deck table's two columns at the most even single cut (#1493)")
    a = ap.parse_args(argv)
    idx = CardIndex.load(Path(a.index))
    if a.shield_table:
        do.set_shield_pool_provider(do.load_shield_table(a.shield_table))
    if a.batch:
        pages = json.loads(Path(a.batch).read_text(encoding="utf-8"))
        od = Path(a.outdir or "migration-dryrun")
        od.mkdir(parents=True, exist_ok=True)
        report = {}
        for t in sorted(pages):
            txt = pages[t]["text"] if isinstance(pages[t], dict) else pages[t]
            r = migrate(txt, t, idx, online=a.online, layout=a.layout, rebalance=a.rebalance)
            safe = re.sub(r"[^A-Za-z0-9._-]+", "_", t)[:150]
            if r.changed:
                (od / f"{safe}.diff").write_text(unified(txt, r.text, t), encoding="utf-8")
                (od / f"{safe}.new.wiki").write_text(r.text, encoding="utf-8")
            report[t] = {"changed": r.changed, "deck_before": r.deck_before, "deck_after": r.deck_after,
                         "changes": r.changes, "flags": r.flags, "talk": r.talk}
        (od / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
        idx.save()
        print(json.dumps({"pages": len(report), "changed": sum(v["changed"] for v in report.values())}))
        return 0
    txt = Path(a.page).read_text(encoding="utf-8")
    r = migrate(txt, a.title or Path(a.page).stem, idx, online=a.online, layout=a.layout, rebalance=a.rebalance)
    idx.save()
    if a.out:
        Path(a.out).write_text(r.text, encoding="utf-8")
    else:
        sys.stdout.write(unified(txt, r.text, a.title or a.page))
    rep = {"changed": r.changed, "deck_before": r.deck_before, "deck_after": r.deck_after,
           "changes": r.changes, "flags": r.flags, "talk": r.talk}
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    else:
        print(json.dumps(rep, indent=1, ensure_ascii=False), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
