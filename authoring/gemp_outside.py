#!/usr/bin/env python3
"""Deck part vs. outside-the-deck split for GEMP importables (swccg-guild/work#1486, #1415 decision D).

GEMP counts only `<card>` entries toward the 60; Defensive Shields and every other card kept outside the deck go in
`<cardOutsideDeck>` (one bucket in GEMP: shields, cards under the Starting Effect, Hidden Base systems, Jedi Tests, ...).
The old converters left shields out of the file or, worse, mapped them to the same-title Effect/Interrupt inside the 60
(Death Star Sentry -> 1_213), so ~915 files had 61-72 `<card>` entries and GEMP refused them at a 60-card table.

Page layouts read here (the `== Decklist ==` section and the sections that follow it):
  * in-table card-type block `'''Defensive Shield'''` / `'''Defensive Shields'''` (old layout: outside, group "shield");
  * a section `== Defensive Shields ==` (outside, group "shield");
  * the #1415 format (classic, and the #1493 compact layout: heading `=== Outside the deck (not part of the 60) ===`,
    list groups wrapped in a column `<div>`, a sub-labelled group as one line `'''Label''': card, 2x card`):
    a heading `=== Outside the deck ===`, then `'''Under the Starting Effect'''` (group "under") and
    `'''Other cards outside the deck'''` (group "other", with optional bold sub-labels). On a page that has this heading,
    a `'''Defensive Shield'''` type block above it is part of the 60 (decision C: shields may be played in the deck).

Outside cards resolve through `resolve_outside`: an explicit wiki article -> GEMP id map first (the card article's
`|gemp_id=`), then the Defensive Shield printing of that title, then the ordinary deck-card resolver (The Mythrol,
Hidden Base systems, Jabba's Prize ...).
"""
from __future__ import annotations

import re
from functools import lru_cache
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

PLAIN_QTY_ITEM = re.compile(r"^\*+#?\s*(\d+)\s*[x×]\s+([^\[{\n]+?)\s*$")
BOLD_LABEL = re.compile(r"^'''(.+?)'''\s*(?:\(\d+\))?\s*:?\s*$")
HEADING = re.compile(r"^(=+)\s*(.*?)\s*\1\s*$")
SHIELD_LABEL = re.compile(r"^defensive shields?(?:\s*\(\d+\))?$", re.I)
OUTSIDE_HEAD = re.compile(r"^outside the deck\b", re.I)
UNDER_LABEL = re.compile(r"^under the starting effect\b", re.I)
OTHER_LABEL = re.compile(r"^other(?: cards outside the deck)?\b", re.I)
# compact layout (#1493): a sub-labelled group on one line, e.g. '''Hidden Base systems''' (note): {{CardLink|..}}, 2x [[..]]
INLINE_GROUP = re.compile(r"^'''(.+?)'''(?:\s*\([^()]*\))?\s*:\s*(\S.*)$")
INLINE_ITEM = re.compile(r"(?:(\d+)\s*[x\u00d7]\s*)?(\{\{CardLink\|[^}]*\}\}|\[\[[^\]]+\]\])")
SHIELD_SECTION = re.compile(r"^(?:defensive )?shields?(?:\s*\(\d+\))?$", re.I)


@dataclass
class Row:
    qty: int
    title: str
    hint: str | None  # "DARK" for a "Title (Dark)" dest
    group: str  # "deck" | "shield" | "under" | "other"
    label: str = ""  # the card-type / sub-group bold label above the row
    image: str = ""  # the CardLink image file (its prefix names the printing: "V4-L-solo.gif" = Virtual Set 4)


@dataclass
class DeckParts:
    deck: list[Row] = field(default_factory=list)
    outside: list[Row] = field(default_factory=list)
    layout: set[str] = field(default_factory=set)  # "shield-block", "shield-section", "outside-format"

    @property
    def deck_qty(self) -> int:
        return sum(r.qty for r in self.deck)

    @property
    def outside_qty(self) -> int:
        return sum(r.qty for r in self.outside)


def _row(line: str) -> tuple[int, str, str | None, str] | None:
    s = line.strip()
    if not s.startswith("*"):
        return None
    m = re.match(
        r"^\*+#?\s*(?:(\d+)\s*[x×]\s*)?(?:\{\{CardLink\|([^}|]+)(?:\|([^}|]*))?(?:\|[^}]*)?\}\}"
        r"|\[\[([^\]|]+)(?:\|[^\]]+)?\]\])",
        s,
    )
    image = ""
    if m:
        qty = int(m.group(1) or 1)
        dest = (m.group(2) or m.group(4) or "").strip()
        image = (m.group(3) or "").strip() if m.group(2) else ""
    else:
        m = PLAIN_QTY_ITEM.match(s)
        if not m:
            return None
        qty, dest = int(m.group(1)), m.group(2).strip()
    dest = dest.split("  #")[0].strip()
    if not re.search(r"[A-Za-z0-9]", dest) or dest.lower().startswith(("file:", "category:", "media:")):
        return None
    hint = None
    if dest.endswith(" (Dark)"):
        dest, hint = dest[: -len(" (Dark)")], "DARK"
    return qty, dest, hint, image


def _decklist_and_after(text: str) -> list[tuple[str, str]]:
    """[(level-2 heading, body)] for `== Decklist ==` and the level-2 sections after it that hold cards."""
    out = []
    parts = re.split(r"^(==[^=].*?==)\s*$", text, flags=re.M)
    seen = False
    for i in range(1, len(parts), 2):
        name = parts[i].strip("= ").strip()
        body = parts[i + 1] if i + 1 < len(parts) else ""
        if re.match(r"^decklist\b", name, re.I):
            seen = True
            out.append((name, body))
        elif seen and (SHIELD_SECTION.match(name) or OUTSIDE_HEAD.match(name)):
            out.append((name, body))
        elif seen and re.match(r"^(scan|see also|sources?|references|strategy|notes?|introduction|deck info)\b", name, re.I):
            continue
    return out


def split_decklist(text: str) -> DeckParts:
    """Split a deck page into the 60 (deck rows) and the cards kept outside the deck."""
    parts = DeckParts()
    sections = _decklist_and_after(text)
    new_format = bool(re.search(r"^=+\s*Outside the deck\b", text, re.M | re.I))
    if new_format:
        parts.layout.add("outside-format")
    for name, body in sections:
        if SHIELD_SECTION.match(name):
            mode, sub = "shield", name
            parts.layout.add("shield-section")
        elif OUTSIDE_HEAD.match(name):
            mode, sub = "other", name
        else:
            mode, sub = "deck", ""
        base_mode = mode
        label = ""
        out_level = None
        for raw in body.splitlines():
            line = raw.strip()
            h = HEADING.match(line)
            if h:
                lvl, title = len(h.group(1)), h.group(2)
                if OUTSIDE_HEAD.match(title):
                    mode, out_level, label = "other", lvl, ""
                elif SHIELD_SECTION.match(title) and not new_format:
                    mode, label = "shield", title
                    parts.layout.add("shield-section")
                elif out_level is not None and lvl > out_level:
                    if UNDER_LABEL.match(title):
                        mode = "under"
                    elif OTHER_LABEL.match(title):
                        mode = "other"
                    label = title
                else:
                    out_level = None
                    mode, label = base_mode, ""
                continue
            b = BOLD_LABEL.match(line)
            if b:
                lab = b.group(1).strip()
                if mode in ("under", "other") or (out_level is not None):
                    # any label in the outside block other than Under the Starting Effect is an outside group
                    mode = "under" if UNDER_LABEL.match(lab) else "other"
                    label = lab
                elif base_mode == "deck":
                    if SHIELD_LABEL.match(lab) and not new_format:
                        mode = "shield"
                        parts.layout.add("shield-block")
                    else:
                        mode = "deck"
                    label = lab
                continue
            g = INLINE_GROUP.match(line) if mode in ("under", "other") else None
            if g:
                for it in INLINE_ITEM.finditer(g.group(2)):
                    r = _row("* " + (f"{it.group(1)}x " if it.group(1) else "") + it.group(2))
                    if r:
                        parts.outside.append(Row(r[0], r[1], r[2], "other", g.group(1).strip(), r[3]))
                mode, label = "other", ""
                continue
            if line.startswith("|}") and mode == "shield" and base_mode == "deck":
                mode, label = "deck", ""
                continue
            r = _row(line)
            if not r:
                continue
            row = Row(r[0], r[1], r[2], mode, label, r[3])
            (parts.deck if mode == "deck" else parts.outside).append(row)
    return parts


# CardLink image prefix -> GEMP set (Decipher sets and the Virtual Modern "V<n>" images)
IMAGE_SET = {
    "Premiere": 1, "ANH": 2, "Hoth": 3, "Dagobah": 4, "CC": 5, "JP": 6, "SE": 7, "Endor": 8, "DS2": 9, "Ref2": 10,
    "Tat": 11, "Cor": 12, "Ref3": 13, "Theed": 14, "Jedi": 102, "RL": 103, "OTSD": 106, "EP": 108, "ECC": 109,
    "EJP": 110, "TA": 111, "JPSD": 112,
}


def image_set(image: str) -> int | None:
    m = re.match(r"^([A-Za-z0-9]+)-[LD]-", image or "")
    if not m:
        return None
    p = m.group(1)
    v = re.fullmatch(r"V(\d{1,2})", p)
    if v:
        return 200 + int(v.group(1))
    return IMAGE_SET.get(p)


def prefer_image_printing(card: dict | None, image: str, title: str) -> dict | None:
    """When the resolver picked another printing of the same card title than the CardLink image shows, use the
    image's printing ("Solo" with V4-L-solo.gif is Virtual Set 4 204_11, not 15_14). Titles with "(V)" keep the
    resolver's pick: their image is often the underlying Decipher card."""
    import gemp_importable as gi
    import gemp_map

    want = image_set(image)
    if not card or want is None or gi.is_virtual_title(title) or gi.set_num(card["cardId"]) == want:
        return card
    key = gemp_map._norm_q(card.get("title") or "")
    side = (card.get("side") or "").upper()
    alt = [
        c for c in gemp_map.title_cards()
        if gi.set_num(c["cardId"]) == want and (c.get("side") or "").upper() == side
        and gemp_map._norm_q(c.get("title") or "") == key and gemp_map.in_target(c["cardId"])
        and (c.get("cardCategory") or "") == (card.get("cardCategory") or "")
    ]
    alt.sort(key=lambda c: gi.card_id_key(c["cardId"]))
    return alt[0] if alt else card


def xml_comment(text: str) -> str:
    """An XML comment line (GEMP's importer reads only <card>/<cardOutsideDeck> elements and skips comments)."""
    t = re.sub(r"\s+", " ", re.sub(r"-{2,}", "-", text)).strip().rstrip("-").strip()
    return f"    <!-- {t} -->"


def xml_lines(deck: list[dict], outside: list[dict], notes: list[str] | None = None) -> str:
    """GEMP deck XML: comment lines (versions played that have no GEMP card yet: the stand-in written for each,
    , work#1486), one `<card>` per deck copy, then one `<cardOutsideDeck>` per outside copy."""
    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="no"?>', "<deck>"]
    lines += [xml_comment(n) for n in dict.fromkeys(notes or [])]
    for tag, cards in (("card", deck), ("cardOutsideDeck", outside)):
        for c in cards:
            hz = "true" if (c.get("cardSubtype") or "").upper() == "SITE" else "false"
            lines.append(
                f'    <{tag} blueprintId="{escape(c["cardId"])}" horizontal="{hz}" '
                f'title="{escape(c["title"], {chr(34): "&quot;"})}"/>'
            )
    lines += ["</deck>", ""]
    return "\n".join(lines)


def is_shield(card: dict | None) -> bool:
    return bool(card) and "DEFENSIVE_SHIELD" in (card.get("cardCategory") or "").upper().replace(" ", "_")


@lru_cache(maxsize=None)
def shield_pool(side: str) -> list[dict]:
    import gemp_map

    side_u = "LIGHT" if side.upper() in {"LS", "LIGHT"} else "DARK"
    return tuple(c for c in gemp_map.title_cards() if (c.get("side") or "").upper() == side_u and is_shield(c))


def _base_title(t: str) -> str:
    t = re.sub(r"\s*\((?:V|AI|ALT|Errata(?: \d+)?)\)", "", t)
    return re.sub(r"\s+", " ", t).strip()


@lru_cache(maxsize=None)
def shield_lookup(title: str, side: str) -> dict | None:
    """The Defensive Shield printing for a wiki title. "(V)" picks a Virtual printing, else the Decipher one."""
    import gemp_importable as gi
    import gemp_map

    pool = shield_pool(side)
    if not pool:
        return None
    cands, hints = gemp_map.strip_title(title)
    want_v = gi.is_virtual_title(title)
    for cand in cands + [_base_title(c) for c in cands]:
        key = gemp_map._norm_q(_base_title(cand))
        hit = [c for c in pool if gemp_map._norm_q(_base_title(c.get("title") or "")) == key]
        if not hit:
            continue
        if want_v:
            hit = [c for c in hit if c.get("hasVirtualSuffix") or gi.set_num(c["cardId"]) >= 200]
        else:
            hit = [c for c in hit if gi.set_num(c["cardId"]) < 200] or hit
        if not hit:
            continue
        hit.sort(key=lambda c: (not gemp_map.in_target(c["cardId"]),) + tuple(gi.card_id_key(c["cardId"])))
        return hit[0]
    return None


@lru_cache(maxsize=None)
def card_by_id(gid: str, side: str, title: str) -> dict | None:
    import gemp_map

    for c in gemp_map.all_cards():
        if c["cardId"] == gid:
            return c
    target = gemp_map.alias_target(gid)
    if not target and gemp_map.is_text_state(gid) and gemp_map.in_target(gid):
        # Card203_013o has no "* Title:" header, so the class index lacks it: same card as the bare id, older text
        target = gemp_map.bare_id(gid)
    if target:
        for c in gemp_map.all_cards():
            if c["cardId"] == target:
                return {**c, "cardId": gid}
    return None


# Two slips of these cards spell the title differently, and GEMP has one of the spellings.
# {set: {title on the slip: title in GEMP}}
OVS_SLIP_TITLES = {
    1101: {"Bo Shek": "BoShek"},
    1102: {"We're All Going To Be A Lot Thinner": "We're All Gonna Be A Lot Thinner!", "Tactical Recall": "Tactical Re-Call"},
    1103: {"IT-0": "IT-O (Eyetee-Oh)", "Advance Preparation": "Advanced Preparation"},
    1104: {"Self Destruct Mechanism": "Self-Destruct Mechanism"},
}
OVS_TAG = re.compile(r"\((?:Virtual Set (\d+)(?::[^()]*)?|Virtual Set: Defensive Shields)\)")


@lru_cache(maxsize=None)
def ovs_lookup(title: str, side: str) -> dict | None:
    """A Virtual Original slip named by its set, e.g. "Dash In Rogue 10 (Virtual Set 1)" -> GEMP set 1101, or
    "Aim High (V) (Virtual Set: Defensive Shields)" -> set 1100 (swccg-card-identity). The bare id is the card;
    "(Original)" / "(Errata N)" text states are not written (GEMP treats them as the same card for deck building)."""
    import gemp_importable as gi
    import gemp_map

    m = OVS_TAG.search(title)
    if not m:
        return None
    set_no = 1100 + int(m.group(1)) if m.group(1) else 1100
    base = title[: m.start()].strip()
    base = _base_title(re.sub(r"\s*\((?:Original|Errata(?: \d+)?|Remastered \d+)\)", "", base))
    base = base.split(" / ")[0].strip()
    base = OVS_SLIP_TITLES.get(set_no, {}).get(base, base)
    side_u = "LIGHT" if side.upper() in {"LS", "LIGHT"} else "DARK"
    key = gemp_map._norm_q(base)
    hit = [
        c for c in gemp_map.title_cards()
        if gi.set_num(c["cardId"]) == set_no and (c.get("side") or "").upper() == side_u
        and gemp_map._norm_q(_base_title((c.get("title") or "").split(" / ")[0])) == key
        and gemp_map.in_target(c["cardId"])
    ]
    hit.sort(key=lambda c: gi.card_id_key(c["cardId"]))
    return hit[0] if hit else None


def article_card(title: str, side: str, article_ids: dict[str, str] | None) -> dict | None:
    """The blueprint named by the wiki card article's `|gemp_id=`, when swccg-gemp has it and the side matches."""
    import gemp_map

    t = title.replace("\u2022", "").strip()
    gid = (article_ids or {}).get(title) or (article_ids or {}).get(t)
    if gid and not gemp_map.in_target(gid):
        # a text-state id ("1200_1o" = printed text) is legal only in Anything Goes: write the bare card id
        gid = re.sub(r"^(\d+_\d+)(?:o|d)\d?$", r"\1", gid)
    if not gid or not gemp_map.in_target(gid):
        return None
    c = card_by_id(gid, side, t)
    side_u = "LIGHT" if side.upper() in {"LS", "LIGHT"} else "DARK"
    if c and (c.get("side") or "").upper() in ("", side_u):
        return c
    return None


@lru_cache(maxsize=None)
def resolve_title(title: str, side: str) -> dict | None:
    """gemp_map.resolve, memoised (a regeneration run resolves the same titles thousands of times)."""
    import gemp_map

    return gemp_map.resolve(title, side)[0]


def resolve_outside(title: str, side: str, group: str, article_ids: dict[str, str] | None = None) -> dict | None:
    """GEMP blueprint for a card kept outside the deck."""
    import gemp_map

    t = title.replace("•", "").strip()
    gid = (article_ids or {}).get(title) or (article_ids or {}).get(t)
    if gid and gemp_map.in_target(gid):
        c = card_by_id(gid, side, t)
        if c:
            return c
    if group in ("shield", "under"):
        c = shield_lookup(t, side)
        if c:
            return c
    c = resolve_title(t, side)
    if c:
        return c
    return shield_lookup(t, side)


def resolve_deck_card(title: str, side: str, article_ids: dict[str, str] | None = None, label: str = "") -> dict | None:
    """Deck-part card. A row under a "Defensive Shield" type heading in the 60 (decision C) is the shield."""
    import gemp_map

    t = title.replace("•", "").strip()
    gid = (article_ids or {}).get(title) or (article_ids or {}).get(t)
    if gid and gemp_map.in_target(gid) and SHIELD_LABEL.match(label or ""):
        c = card_by_id(gid, side, t)
        if c:
            return c
    if SHIELD_LABEL.match(label or ""):
        c = shield_lookup(t, side)
        if c:
            return c
    c = resolve_title(t, side)
    if c:
        return c
    # a Defensive Shield listed inside the 60 under another heading (legal, decision C): its own printing
    if gid and gemp_map.in_target(gid):
        c = card_by_id(gid, side, t)
        if c and is_shield(c):
            return c
    return shield_lookup(t, side)


_QUAL = re.compile(r"\s*\((?!V\)|Dark\)|Light\))[^()]*(?:\([^()]*\)[^()]*)*\)")


def stand_in(title: str, side: str) -> dict | None:
    """Nearest current GEMP card of the same title for a linked version with no card page data and no GEMP card
    (work#1486): "Imperial Decree (V) (Virtual Set 0, Original)" -> the current Imperial Decree (V).
    Never drops "(V)" (a Virtual card is not its Decipher namesake). None when no card of that title exists on this
    side; the row's type heading is never tried ("Location" became Location, Location, Location; work#1761)."""
    import gemp_map

    t = title.replace("\u2022", "").strip()
    base = _QUAL.sub("", t).strip()
    card = resolve_title(base, side) if base else None
    return card if card and gemp_map.in_target(card["cardId"]) else None
