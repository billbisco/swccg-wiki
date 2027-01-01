#!/usr/bin/env python3
"""Wiki card version page -> its own swccg-gemp blueprint, checked by game text (swccg-guild/work#1486).

the project's principle: every card version played needs its own GEMP card with the text the players had. An importable
therefore writes the blueprint of the version the deck page links, not the current card of the same title:

  0. a version that was read and judged: the card in gemp-data/version-verdicts.tsv;
  1. the version page's ids: `|gemp_id=`, then `|card_uid=` (refs and "^" image marks dropped);
  2. an id counts when swccg-gemp has it: a card class, including the text-state classes (`Card1_019o` = 1_19o,
     `Card110_012o`, `Card2_045d`), or a `blueprintMapping.txt` alias line (gemp_map);
  3. the class's game text (setGameText / location side texts, inherited through `extends`) must match the version
     page's `game_text` (ratio >= 0.95 after the coverage study's normaliser, /mnt/user-data/outputs/gemp-coverage/tools);
     a page that shows a new picture with the words of an older text ("Rey (PC Errata 2022 card)") gets that text's
     id: a state of the same printing that has exactly the page's words comes before an id that only comes close;
  4. otherwise another class of the same printing family or of the same game title and side whose text matches;
  5. no class has the version's text: the nearest card of the same title and line (Decipher, Original Virtual,
     Legacy, Modern) stands in and the importable gets a comment line naming the version played. These fallbacks are
     the swccg-gemp coding backlog.

`pick(page_title, fields, side, current)` returns a Pick; `current` is the blueprint the title resolver would write.
"""
from __future__ import annotations

import difflib
import glob
import html
import os
import re
from dataclasses import dataclass
from functools import lru_cache

import gemp_map

MATCH = 0.95
VERDICTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gemp-data", "version-verdicts.tsv")
IDRE = re.compile(r"(?<![0-9A-Za-z_])(\d{1,4}_\d+(?:ai)?(?:o\d?|d)?)(?![0-9A-Za-z])")
REF = re.compile(r"<ref[^>]*/>|<ref.*?</ref>", re.S)


# ---------------------------------------------------------------------------------------------- the wiki page
def infobox(text: str) -> dict[str, str]:
    """`|field=value` lines of a card page's {{Card}} infobox (first occurrence; continuation lines appended)."""
    f: dict[str, str] = {}
    cur = None
    for line in (text or "").split("\n"):
        m = re.match(r"^\|\s*([a-z_0-9]+)\s*=(.*)$", line)
        if m:
            cur = m.group(1) if m.group(1) not in f else None
            if cur:
                f[cur] = m.group(2).strip()
        elif line.startswith("}}") or line.startswith("|") or line.startswith("=="):
            cur = None
        elif cur:
            f[cur] += "\n" + line.strip()
    return f


def ids_of(fields: dict[str, str]) -> list[str]:
    """`|gemp_id=` first; `|card_uid=` when gemp_id names nothing. Wiki-only ids (`1_19-DE`) are skipped."""
    for k in ("gemp_id", "card_uid"):
        v = REF.sub("", fields.get(k) or "").replace("^", "")
        out = []
        for m in IDRE.finditer(v):
            if not re.match(r"-[A-Z]", v[m.end():m.end() + 2]) and m.group(1) not in out:
                out.append(m.group(1))
        if out:
            return out
    return []


def game_title(page_title: str, fields: dict[str, str]) -> str:
    t = fields.get("title") or re.sub(r"\s*\([^()]*\)\s*$", "", page_title)
    t = re.sub(r"<[^>]+>|'''|''", "", REF.sub("", t)).replace("•", "")
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


# ------------------------------------------------------------------------------------------ text normaliser
# Same normaliser as the coverage study (gemp-coverage/tools/analyze.py): wiki markup, ▲/▼, [Pilot] N, Maintain /
# Recycle / Sacrifice, number words, objective side headings.
DROP = {"take", "into", "hand", "from", "reserve", "deck", "reshuffle", "deploy", "download", "upload", "downloaded",
        "uploaded", "a", "an", "the", "force", "your", "to", "of"}


def norm(s: str, drop: bool = True) -> list[str]:
    """Words of a text. `drop=False` keeps the words in DROP: two texts can differ in those alone."""
    s = html.unescape(s or "").replace("{{!}}", "|").replace("▲", " upload ").replace("▼", " download ")
    s = REF.sub("", s)
    s = re.sub(r"<br\s*/?>", "\n", s)  # a side's heading ends there, not with the paragraph
    s = s.replace("'''", "").replace("''", "")
    s = re.sub(r"\b\d+ side\s*[—–-]+\s*[^\n]*?(?=\s{2,}|\n|$)", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\{\{[^{}|]*\|([^{}]*)\}\}", lambda m: m.group(1).split("|")[0], s)
    s = re.sub(r"\{\{([^{}]*)\}\}", r"\1", s)
    s = s.replace('\\"', '"').replace("\\n", " ")
    s = s.lower().replace("’", "'").replace("‘", "'")
    s = re.sub(r"\b(light|dark)( side)?\s*:", " ", s)
    s = re.sub(r"adds (\d) to (?:the )?power of anything (?:he|she|it) pilots", r"pilot \1", s)
    s = re.sub(r"use (\d) force to maintain", r"maintain use \1", s)
    s = re.sub(r"(?:or )?lose (\d) force to place in used pile", r"recycle lose \1", s)
    s = re.sub(r"(?:or )?place out of play", r"sacrifice", s)
    s = s.replace("-", " ").replace("'", "")
    s = re.sub(r"\bcan not\b", "cannot", s)
    s = re.sub(r"\bre (draw|deploy|circulate)", r"re\1", s)
    for a, b in (("one", "1"), ("two", "2"), ("three", "3"), ("four", "4"), ("five", "5"), ("six", "6"),
                 ("iii", "3"), ("ii", "2")):
        s = re.sub(r"\b" + a + r"\b", b, s)
    s = re.sub(r"([<>=])", r" \1 ", s)
    s = re.sub(r"[^a-z0-9<>=+]+", " ", s)
    return [w for w in s.split() if not drop or w not in DROP]


def ratio(a: list[str], b: list[str]) -> float | None:
    if not a or not b:
        return None
    if a == b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def page_text(fields: dict[str, str], drop: bool = True) -> list[str]:
    parts = [fields.get("game_text", "")]
    for k in ("light_game_text", "dark_game_text", "front_game_text", "back_game_text"):
        if fields.get(k):
            parts.append(fields[k])
    return norm(" ".join(parts), drop)


# ---------------------------------------------------------------------------------------------- swccg-gemp
def _grab(src: str, fn: str) -> list[str]:
    out = []
    for m in re.finditer(fn + r'\s*\(\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+)\)', src):
        out.append("".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1))))
    return out


def _until(src: str) -> str:
    """"2023-02-20" of an older text: the day it was replaced (the second date of its TextState); else ""."""
    m = re.search(r"LocalDate\.of\([\d, ]+\),\s*LocalDate\.of\((\d+), (\d+), (\d+)\)", src)
    return "%04d-%02d-%02d" % tuple(map(int, m.groups())) if m else ""


@lru_cache(maxsize=None)
def classes() -> dict[str, dict]:
    """Every card class of swccg-gemp (GEMP_FORK): game texts, `extends`, title, side."""
    out: dict[str, dict] = {}
    root = gemp_map.FORK
    for p in glob.glob(str(root / "**" / "Card*_*.java"), recursive=True):
        b = os.path.basename(p)[4:-5]
        m = re.match(r"^(\d+)_0*(\d+)([A-Za-z0-9_]*)$", b)
        if not m:
            continue
        cid = f"{m.group(1)}_{m.group(2)}{m.group(3)}"
        s = open(p, encoding="utf-8", errors="replace").read()
        ext = re.search(r"extends\s+Card(\d+)_0*(\d+)(\w*)", s)
        t = re.search(r"^\s*\* Title: (.+)$", s, re.M)
        tc = re.search(r"\bsuper\([^;]*?\bTitle\.(\w+)", s) if not t else None  # no "* Title:" header (Card1262_023)
        out[cid] = {"gt": " || ".join(_grab(s, "setGameText")), "ls": " ".join(_grab(s, "setLocationLightSideGameText")),
                    "ds": " ".join(_grab(s, "setLocationDarkSideGameText")),
                    "extends": f"{ext.group(1)}_{ext.group(2)}{ext.group(3)}" if ext else "",
                    "title": t.group(1).strip() if t else tc.group(1).replace("_", " ") if tc else "",
                    "until": _until(s),
                    "shield": bool(re.search(r"extends\s+AbstractDefensiveShield\b", s)),
                    "side": "Dark" if "/dark/" in p.replace(os.sep, "/") else "Light" if "/light/" in p.replace(os.sep, "/") else ""}
    return out


def class_of(cid: str | None) -> str | None:
    """The class an id loads: itself, or the alias chain's target."""
    if not cid:
        return None
    cl = classes()
    if cid in cl:
        return cid
    t = gemp_map.alias_target(cid)
    return t if t in cl else None


def is_shield_class(cid: str | None, depth: int = 0) -> bool:
    """The class an id loads is a Defensive Shield (directly, or through the card class it extends)."""
    c = classes().get(class_of(cid) or "")
    return bool(c) and (c["shield"] or (depth < 3 and bool(c["extends"]) and is_shield_class(c["extends"], depth + 1)))


def _resolved(cid: str, depth: int = 0) -> dict | None:
    c = classes().get(cid)
    if not c:
        return None
    c = dict(c)
    if c["extends"] and depth < 3:
        p = _resolved(c["extends"], depth + 1)
        if p:
            if not (c["gt"] or c["ls"] or c["ds"]):
                return p
            for k in ("ls", "ds"):
                if not c[k] and p[k] and (c["ls"] or c["ds"]):
                    c[k] = p[k]
    return c


@lru_cache(maxsize=None)
def class_texts(cid: str, drop: bool = True) -> tuple:
    c = _resolved(cid)
    if not c:
        return ()
    v = []
    back = _resolved(cid + "_BACK")  # a state can inherit its back side's text
    if back and back["gt"]:
        v.append(norm(c["gt"] + " " + back["gt"], drop))
    if c["gt"]:
        v.append(norm(c["gt"], drop))
    if c["ls"] or c["ds"]:
        v += [norm(c["ls"] + " " + c["ds"], drop), norm(c["ds"] + " " + c["ls"], drop)]
    return tuple(tuple(x) for x in v if x)


def text_ratio(words: list[str], cid: str | None, drop: bool = True) -> float | None:
    k = class_of(cid)
    rs = [r for r in (ratio(words, list(g)) for g in class_texts(k, drop)) if r is not None] if k else []
    return max(rs) if rs else None


def exact_state(fields: dict[str, str], cid: str) -> str | None:
    """The state of the same printing with exactly the page's words, when `cid` itself has other words."""
    full = page_text(fields, drop=False)
    if not full or text_ratio(full, cid, False) == 1.0:
        return None
    same = [c for c in family(cid) if _in_target(c) and class_of(c) and text_ratio(full, c, False) == 1.0]
    return min(same, key=lambda c: (gemp_map.is_text_state(c), c)) if same else None


def _tn(t: str) -> str:
    t = re.sub(r"<[^>]+>|'''|''", "", t or "").replace("•", "").replace("’", "'")
    return re.sub(r"\s+", " ", gemp_map._fold_accents(t)).strip().casefold()


@lru_cache(maxsize=None)
def by_title() -> dict[tuple[str, str], list[str]]:
    out: dict[tuple[str, str], list[str]] = {}
    for cid, c in classes().items():
        if cid.endswith("_BACK") or not c["title"]:
            continue
        for t in {_tn(c["title"]), _tn(re.sub(r"\s*\((V|AI)\)\s*$", "", c["title"]))}:
            out.setdefault((t, c["side"]), []).append(cid)
    return out


def line_of(cid: str | None) -> str | None:
    """Decipher (D), Original Virtual (O), Legacy (L), Modern (M; 7xx = blanked former PC ids)."""
    m = re.match(r"(\d+)_", cid or "")
    if not m:
        return None
    s = int(m.group(1))
    if s < 200 or 1300 <= s < 1400:
        return "D"
    if 1100 <= s <= 1117:
        return "O"
    if s == 601 or 1200 <= s <= 2299:
        return "L"  # PC's 601 "Legacy" set holds the Virtual Block cards (blueprintMapping 1200_9 -> 601_67)
    return "M"  # 200-599; 7xx blanked former PC ids


def page_line(page_title: str, fields: dict[str, str], ids: list[str]) -> str | None:
    if ids:
        return line_of(ids[0])
    er = (fields.get("era") or "").lower()
    st = (fields.get("set") or "")
    if "virtual original" in er or re.search(r"\(Virtual Set \d+: ", page_title):
        return "O"
    if "virtual legacy" in er or re.search(r"\(Virtual Block|Virtual Shields", page_title):
        return "L"
    if "virtual modern" in er or "(V)" in page_title or re.match(r"Virtual Set \d+", st.strip()):
        return "M"
    if "decipher" in er or "decipher" in (fields.get("publisher") or "").lower():
        return "D"
    return None


def on_line(cid: str, line: str | None) -> bool:
    """PC's 601 set keeps the retired Virtual Modern texts as well as the Virtual Block cards: it is on both lines."""
    return line is None or line_of(cid) == line or (line == "M" and (class_of(cid) or "").startswith("601_"))


# Lines a version may be written as, nearest first. Decipher versions stay Decipher; Virtual versions move between
# the Virtual lines only (the PC renumbered Modern cards into Legacy 601; Legacy sheets reissue Original Virtual cards).
AFFINITY = {"D": ["D"], "M": ["M", "L", "O"], "L": ["L", "M", "O"], "O": ["O", "L", "M"]}


def family(cid: str) -> list[str]:
    """Other classes of the same printing: bare / text states, and Legacy 12xx <-> 22xx sheet versions."""
    m = re.match(r"^(\d+)_(\d+)(ai)?(o\d?|d)?$", cid or "")
    if not m:
        return []
    s, n, ai = int(m.group(1)), int(m.group(2)), m.group(3) or ""
    out = [f"{s}_{n}{ai}"] + [f"{s}_{n}{ai}{st}" for st in ("o", "d", "o1", "o2", "o3")]
    if 1200 <= s <= 1299 or 2200 <= s <= 2299:
        cs, base = (s if s < 2000 else s - 1000), n % 1000
        out += [f"{cs}_{base}{ai}"] + [f"{cs + 1000}_{base + 1000 * k}{ai}" for k in range(6)]
    return [x for x in dict.fromkeys(out) if x != cid]


LINE_NAME = {"D": "Decipher", "O": "Original Virtual", "L": "Legacy", "M": "Virtual Modern"}


def _title(cid: str) -> str:
    return gemp_map.db_title(cid) or classes().get(class_of(cid) or "", {}).get("title") or "?"


# ---------------------------------------------------------------------------------------------------- pick
@dataclass
class Pick:
    card_id: str | None  # the blueprint to write (None: no card of this title and line)
    own: bool  # True: GEMP has this version (its id, or a class with its text)
    how: str
    note: str | None = None  # comment line for the importable when a stand-in is written


def _in_target(cid: str | None) -> bool:
    return bool(cid) and gemp_map.in_target(cid)


# a version some pages repeat in |title= ("Civil Disorder (V) (Virtual Set 0)", work#1798)
_VERSION = re.compile(r"\s*\((?:Virtual (?:Set|Block)|PC|Decipher)\b[^()]*(?:\([^()]*\))?[^()]*\)")


@lru_cache(maxsize=None)
def verdicts() -> dict[tuple[str, str], str]:
    """(version page, "L"/"D") -> the card that plays by its text, from gemp-data/version-verdicts.tsv (#1574)."""
    out = {}
    with open(VERDICTS, encoding="utf-8") as f:
        for line in f:
            if not line.startswith(("#", "page\t")) and line.strip():
                page, side, cid = line.rstrip("\n").split("\t")[:3]
                out[(page, side)] = cid
    return out


def pick(page_title: str, fields: dict[str, str], side: str, current: str | None = None) -> Pick:
    """The blueprint for one version page. `current`: what the title resolver would write (the old behaviour)."""
    read = verdicts().get((page_title, "D" if (side or "").upper().startswith("D") else "L"))
    if read and _in_target(read) and class_of(read):  # a person compared the texts: before any ratio
        return Pick(read, True, "verdict")
    ids = ids_of(fields)
    words = page_text(fields)
    line = page_line(page_title, fields, ids)
    sd = "Dark" if (side or "").upper().startswith("D") else "Light"
    own_ids = [i for i in ids if _in_target(i) and class_of(i)]
    # 1. the page's own id, text checked
    for i in own_ids:
        r = text_ratio(words, i)
        if r is None or r >= MATCH:
            better = exact_state(fields, i) if r is not None else None
            if better:
                return Pick(better, True, f"same words as {better}, not as {i}")
            return Pick(i, True, "page id" + (" (no text to check)" if r is None else ""))
    # 2. a class with this version's text: family of the page ids, same title and side, the resolver's pick
    cands: list[str] = []
    for i in ids:
        cands += [c for c in [i] + family(i) if _in_target(c)]
    gt = game_title(page_title, fields)
    for base in dict.fromkeys((gt, _VERSION.sub("", gt))):  # as written, else without the version
        found = [c for t in dict.fromkeys((_tn(base), _tn(re.sub(r"\s*\((V|AI)\)\s*$", "", base))))
                 for c in by_title().get((t, sd), []) if _in_target(c)]
        cands += found
        if found:
            break
    if current and _in_target(current):
        cands.append(current)
    aff = AFFINITY.get(line, ["D", "M", "L", "O"])
    cands = [c for c in cands if line_of(c) in aff]  # a Virtual version never becomes a Decipher card, nor back
    # a text state without a "* Title:" header is in no title index: it comes with its printing (never as a stand-in)
    states = [y for y in dict.fromkeys(y for x in cands for y in family(x)) if y not in cands and _in_target(y) and line_of(y) in aff]
    scored = [(text_ratio(words, c), c) for c in cands]
    fam = set(family(ids[0])) if ids else set()

    def best(xs):
        return max(xs, key=lambda x: (on_line(x[1], line), -aff.index(line_of(x[1])), round(x[0] or 0, 3), x[1] in fam,
                                      not gemp_map.is_text_state(x[1]), x[1] == current, x[1]))

    good = [(r, c) for r, c in scored + [(text_ratio(words, c), c) for c in states] if r is not None and r >= MATCH]
    same = [(r, c) for r, c in good if on_line(c, line)]
    if same:  # the closest text first, then the version's own line and printing family
        # not for a Modern page: 601 has a withdrawn copy of some of its cards (Dengar With Blaster Carbine (V), 601_6), legal nowhere
        r, c = max(same, key=lambda x: (line == "M" and line_of(x[1]) == "M", round(x[0], 3), line_of(x[1]) == line, x[1] in fam,
                                        not gemp_map.is_text_state(x[1]), x[1] == current, x[1]))
        better = exact_state(fields, c)
        if better:
            r, c = 1.0, better
        return Pick(c, True, f"text match {r:.2f}" + ("" if line_of(c) == line or line is None else " (601)"))
    twin = best(good)[1] if good else None  # same text on another Virtual line: named in the comment
    if not words and not own_ids:
        return Pick(current, False, "no game text on the page; title resolver")
    # 3. no class with this text: nearest card of the same title and line, with a comment line
    stand = None
    if own_ids:
        stand = own_ids[0]  # GEMP's card for this printing id (another text of it)
    else:
        for i in ids:  # the printing's current text (1_19o page -> 1_19)
            b = gemp_map.bare_id(i)
            if _in_target(b) and class_of(b):
                stand = b
                break
    if (fields.get("type") or "").strip().lower() not in ("", "defensive shield"):
        # an Effect / Interrupt in the deck never stands in as the same-title Defensive Shield (Drop! (V), #1486)
        scored = [x for x in scored if not is_shield_class(x[1])]
    if not stand and scored:  # same line first, then the nearest Virtual line (AFFINITY)
        stand = best(scored)[1]
    if not stand:
        return Pick(None, False, f"no card of this title on the {'/'.join(aff)} lines")
    r = text_ratio(words, stand)
    note = f"{page_title} played: GEMP has no card with its text; {stand} ({_title(stand)}) stands in"
    if twin and twin != stand:
        note += f"; {twin} ({_title(twin)}, {LINE_NAME[line_of(twin)]}) has the same text"
    return Pick(stand, False, f"stand-in (text {'?' if r is None else f'{r:.2f}'})", note)
