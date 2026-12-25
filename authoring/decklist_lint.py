#!/usr/bin/env python3
"""Decklist checks for the "Outside the deck" format (swccg-guild/work#1487). Warnings, not errors.

  decklist_lint.py PAGE.wiki [--title T]     # local draft
  decklist_lint.py --title "Page title"       # live page (read-only API)
  decklist_lint.py --batch pages.json         # {title: {"text": ...}} -> one line per warning
Exit 0 unless --strict and a warning was raised. style_lint.py prints these as non-blocking WARN lines.

Warnings:
  DECK-COUNT        the Deck part (every card line outside "Outside the deck") does not total 60
  OUTSIDE-IN-DECK   a card that never counts toward the deck (Jabba's Prize (V), The Mythrol, Luke Skywalker,
                    The Emperor's Prize) is in the Deck part
  UNDER-SE-IN-DECK  under-effect cards (There'll Be Hell To Pay, ...) in the Deck part make it exactly 60 + them:
                    check the scan's Defensive Shields box
  LEGACY-OUTSIDE    an old outside group (Defensive Shield type block, == Defensive Shields ==, Outside deck (...),
                    Additional cards, Hidden Fortress): run decklist_outside_migrate.py
  SHIELD-AS-EFFECT  a Defensive Shield type block on a post-16-Nov-2016 PC web or forum list (not a GEMP export):
                    the cards are main-deck Effects (work#1492); merge them into Effect and link the
                    Effect versions. They count toward the Deck part and are never moved out
  SHIELD-LINK       on such a list, a Deck card links a Defensive Shield page, or a shield sits Under the Starting
                    Effect: check the source (the PC form has had no shields box since 16 Nov 2016)
  COLUMN-BALANCE    the deck table's two columns are uneven: another single cut of the type blocks is more even, and
                    the columns differ by more than 25% of the longer one or by more than the biggest type block
  WRONG-SIDE        a card line (Deck or Outside the deck) links a card page of the other side (a Light deck
                    linking the Dark A New Hope [[Kiffex]] instead of [[Kiffex (Jabba's Palace)]]; ,
                    work#1501). Deck side: the Side line, the Light/Dark Side decks category or LS/DS in the title,
                    only when they agree. Needs decklist-card-index.json with sides (decklist_card_index.py build)
  DECK-CATEGORY     a deck page is in Category:Tournaments: deck pages are in Category:Decklists only (work#1474)
  BLOCK-FORMAT      the Outside the deck block lacks the intro line or uses an unknown sub-group label (classic
                    layout), or breaks the compact layout (#1493: no intro line, list groups in column divs)
  STARTING-EFFECT-VERSION  a link to Knowledge And Defense (V) / Anger, Fear, Aggression (V) is not the version in
                    force on the event date: Virtual Block 4 (12 cards under it before 6 April 2013, 15 from then;
                    work#1526, #1542) or Virtual Modern (Set 0, PC errata 16 Nov 2016, Remastered 31 Jul 2022; work#1544);
                    starting_effect_versions.py. Event date: --event-date / event_date=, else the Date line, else
                    decklist_v3/event_dates.json (every era, from the event pages: decklist_event_dates.py), else the
                    year (a year that holds a version date cannot decide)
  STARTING-EFFECT-COUNT  more cards Under the Starting Effect than the linked version allows: list for review
  VERSION-AFTER-EVENT  a card link in the deck part names a version dated after the deck's event ("Unless you think they are time travelers, please apply this logic everywhere"; work#1544). Says
                    which version was in force (same family, side, game title, card type and printing line), or that
                    none was (listed). Version dates: version-dates.json (version_after_event.py); event dates:
                    --event-date(s), else the event page (event-dates-all.json), else the Published line, else the year.
                    "by" dates and month/year dates that may predate the event are not flagged
  COUNTER-TITLE     a card link names a version by an old counter suffix ("(Errata 2)", "(PC Errata)", "(Card list
                    text)") instead of the printed object ("(PC Errata 2013 card)"): , work#1506
  TYPE-HEADING      a card line in the deck table sits under a '''Type''' heading other than the |type= of the card page it
                    links (Mission is its own heading, never Objective), or a heading is a misspelt type
                    ("Admiral'S Order", "Characters"): , work#1527. decklist_type_heading.fix() regroups
  VERSION-PAIR      an Effect heading holds a line linking a Defensive Shield page or the reverse: the heading may be
                    right and the link the wrong version (work#1492 rule 11); not regrouped
  UNTYPED-GROUP     a heading that is not a card type ("Not identified", "Unknown") whose lines link no card page
  HEADING-ORDER     the deck table's headings are not in the standard order: Objective first, then every other card
                    type A-Z (Mission included: Missions deploy only in the deploy phase), then non-type headings
                    (work#1554). decklist_type_heading.order() sorts and re-cuts the columns
  LOGIC-<RULE>      with --logic CARDS_JSON only: decklist_logic rules on transcribed pages (== Scan ==): REQ-DEPLOY,
                    REQ-OBJECTIVE, OBJECTIVE-COUNT, DUP-LOCATION, DUP-SHIELD, NO-SUCH-CARD, CARD-AFTER-EVENT, NOT-IN-POOL
                    (work#1545; see decklist_logic/README.md). Off by default: it needs card data
A Defensive Shield type block in the table that makes the deck exactly 60 (no Outside the deck block) counts toward
the deck: decision C, the player put those shields in the 60 (work#1491).
Sealed, draft and other limited formats skip DECK-COUNT (their decks are not 60 cards).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import decklist_outside as do  # noqa: E402
import starting_effect_versions as sev  # noqa: E402
import version_after_event as vae  # noqa: E402
from decklist_outside_migrate import parse_page, parse_card, deck_lines, page_date, shields_are_effects, page_source, \
    is_shield_type_block  # noqa: E402

_INDEX = None


def _index():
    """decklist-card-index.json (card types and shield pages), or None when it is not there."""
    global _INDEX
    if _INDEX is None:
        try:
            from decklist_card_index import CardIndex
            _INDEX = CardIndex.load()
        except Exception:  # noqa: BLE001
            _INDEX = False
    return _INDEX or None


_LOGIC = None
_LOGIC_CHECK = None


def set_logic(ctx) -> None:
    """Turn on the transcribed-decklist logic checks (decklist_logic, work#1545 AC3) with a check.LintContext, or off
    with None. Off by default: they need card data (cards.json from decklist_logic/cards.py)."""
    global _LOGIC, _LOGIC_CHECK
    if ctx is not None and _LOGIC_CHECK is None:
        sys.path.insert(0, str(HERE / "decklist_logic"))
        import check as _c  # noqa: E402
        _LOGIC_CHECK = _c
    _LOGIC = ctx


def set_index(index) -> None:
    """Use this CardIndex for the SHIELD-LINK checks (tests, batch runs)."""
    global _INDEX
    _INDEX = index

LIMITED_RX = re.compile(r"(?i)sealed|draft|limited|booster")
# Old version-page suffixes retired by #1506; the version titles now name the printed object.
COUNTER_RX = re.compile(r"\((?:Errata(?: \d+)?|PC Errata(?: \d{4})?|PC Gallery Text|PC Slip Text|PC Rules Supplement"
                        r"|Card list text|July 2016 Errata|Errata August 2008|Errata, 1996)\)\s*$")
LINK_RX = re.compile(r"\[\[([^\[\]{}|#]+)|\{\{CardLink\|([^{}|]+)")


def page_format(text: str) -> str:
    m = re.search(r"'''Format:'''\s*(.*)", text)
    return m.group(1) if m else ""


# A shown card name must not carry a page-title qualifier (a redirect title kept as link text, e.g. "Endor (location)",
# "Tatooine (Coruscant)", "Crossfire (Reflections III)"). "(V)" and the card's own name are fine.
LABEL_RX = re.compile(r"\{\{CardLink\|([^|}]+)\|[^|}]*\|label=([^}]+)\}\}|\[\[([^\]|#]+)\|([^\]]+)\]\]")
LABEL_QUALIFIER_RX = re.compile(
    r" \((?:location|site|system|Light|Dark|Premiere|Special Edition|Coruscant|Theed Palace|Tatooine|Death Star II|"
    r"Reflections (?:II|III)|Remastered 2006|Original|Revised|Unlimited|(?:PC )?Errata(?: \d+)?|Virtual (?:Set|Block) [^)]*|"
    r"Defensive Shield|Virtual Shields|Premium|Limited)\)")


SIDE_LINE_RX = re.compile(r"'''Side:?'''\s*:?\s*\[*(Light|Dark)\b")
SIDE_CAT_RX = re.compile(r"\[\[Category:(Light|Dark) Side decks\b")
SIDE_TITLE_RX = re.compile(r"\b(LS|DS|Light|Dark)\b")


def deck_side(text: str, title: str = "") -> str | None:
    """'Light' / 'Dark' when the Side line, the side category and LS/DS (Light/Dark) in the title agree, else None."""
    seen = set(SIDE_LINE_RX.findall(text)) | set(SIDE_CAT_RX.findall(text))
    seen |= {{"LS": "Light", "DS": "Dark"}.get(w, w) for w in SIDE_TITLE_RX.findall(title or "")}
    return seen.pop() if len(seen) == 1 else None


def wrong_side_links(pg, side: str, idx) -> list[str]:
    """Card lines (Deck part and Outside the deck) whose link target is a card page of the other side."""
    cards = list(deck_lines(pg))
    if pg.block:
        cards += [c for k in range(pg.block[0] + 1, pg.block[1] + 1) if (c := parse_card(k, pg.lines[k]))]
    out = []
    for c in cards:
        other = idx.side_of(c.dest) if c.dest else None
        if other and other != side:
            out.append(f"WRONG-SIDE  {c.visible} links {c.dest}, a {other} Side card, on a {side} Side deck: link the "
                       f"{side} Side card of that title (work#1501)")
    return out


DECIPHER_JABBAS_PRIZE = "Jabba's Prize (Reflections II)"


def _counts_toward_deck(c) -> bool:
    """The Decipher Jabba's Prize (Reflections II, a Dark Side card) counts toward the deck; only the Light Side
    Jabba's Prize (V) / Virtual Block 6 card never does (work#1491: 56 false alarms on <=2006 Carbon Chamber
    Testing decks)."""
    if not do._in(do.base_title(c.visible), ["Jabba's Prize"]) and not do._in(c.visible, ["Jabba's Prize"]):
        return False
    return do.norm(c.dest or "") == do.norm(DECIPHER_JABBAS_PRIZE)


_EVENT_DATES: dict | None = None


def event_date_of(text: str, title: str = "") -> str:
    """The Date line (ISO), the event date in decklist_v3/event_dates.json (all eras, work#1544), or the year (title or
    [[Category:YYYY]]); '' when none is there."""
    global _EVENT_DATES
    m = re.search(r"'''Date:'''\s*(\d{4}-\d\d-\d\d)", text)
    if m:
        return m.group(1)
    if title:
        if _EVENT_DATES is None:
            import decklist_event_dates as ded
            _EVENT_DATES = ded.load()
        if title in _EVENT_DATES:
            return _EVENT_DATES[title]
    m = re.match(r"(\d{4})\b", title or "") or re.search(r"\[\[Category:(\d{4})\]\]", text)
    return m.group(1) if m else ""


def lint_decklist(text: str, title: str = "", event_date: str = "") -> list[str]:
    pg = parse_page(text)
    if pg.rs < 0:
        return []
    out = []
    if "[[Category:Decklists" in text and "[[Category:Tournaments" in text:
        out.append("DECK-CATEGORY  remove [[Category:Tournaments]]: a deck page is in Category:Decklists only")
    deck = deck_lines(pg)
    as_effects = shields_are_effects(text, page_date(text, title, "")[0]) if title else False
    eff_groups = [g for g in pg.groups if as_effects and is_shield_type_block(g)]
    deck += [c for g in eff_groups for c in (parse_card(k, pg.lines[k]) for k in g.cards) if c]
    n = sum(c.qty for c in deck)
    # decision C (#1415): a Defensive Shield type block in the table that makes the deck exactly 60, on a page with no
    # Outside the deck block, holds shields the player put in the 60 (decklist_outside_migrate leaves it as is).
    # Count it toward the deck and do not ask to move it (work#1491). GEMP exports have one outside bucket: not these.
    in60 = [g for g in pg.groups if g not in eff_groups and is_shield_type_block(g)]
    in60_cards = [c for g in in60 for c in (parse_card(k, pg.lines[k]) for k in g.cards) if c]
    if in60 and not pg.block and n != 60 and n + sum(c.qty for c in in60_cards) == 60 and page_source(text) != "gemp":
        deck += in60_cards
        n = 60
        eff_groups = eff_groups + in60
        in60_ok = set(id(g) for g in in60)
    else:
        in60_ok = set()
    if deck and n != 60 and not LIMITED_RX.search(page_format(text)):
        out.append(f"DECK-COUNT  Deck part totals {n}, not 60")
    for c in deck:
        if _counts_toward_deck(c):
            continue
        if do._in(do.base_title(c.visible), do.OUTSIDE_ONLY) or do._in(c.visible, do.OUTSIDE_ONLY):
            out.append(f"OUTSIDE-IN-DECK  {c.visible} never counts toward the deck; list it under Outside the deck")
    cands = [c for c in deck if do._in(c.visible, do.UNDER_SE_CANDIDATES)]
    if cands and n - sum(c.qty for c in cands) == 60:
        out.append("UNDER-SE-IN-DECK  " + "; ".join(f"{c.qty}x {c.visible}" for c in cands)
                   + f" would leave exactly 60: check the scan's Defensive Shields box")
    for m in LABEL_RX.finditer(text):
        lab = (m.group(2) or m.group(4) or "").strip()
        if LABEL_QUALIFIER_RX.search(lab):
            out.append(f"LABEL-QUALIFIER  shown name '{lab}' carries a page-title qualifier; show the card name "
                       "('Endor (location)')")
    side, sidx = deck_side(text, title), _index()
    if side and sidx and hasattr(sidx, "side_of"):
        out += wrong_side_links(pg, side, sidx)
    if sidx:
        import decklist_type_heading as th
        out += [str(i) for i in th.check(text, sidx)]
    cb = do.column_balance(pg.lines, pg.rs, pg.re_)
    if cb and cb["unbalanced"]:
        out.append(f"COLUMN-BALANCE  deck table columns have {cb['left']} and {cb['right']} lines; one cut gives "
                   f"{cb['best_left']} and {cb['best_right']} (decklist_outside_migrate.py --rebalance)")
    for g in eff_groups:
        if id(g) in in60_ok:
            continue
        out.append(f"SHIELD-AS-EFFECT  '{g.header}' group on a post-2016 non-GEMP list: these are main-deck Effects; "
                   "merge them into Effect and link the Effect versions (work#1492)")
    idx = _index() if as_effects else None
    if idx:
        for c in deck:
            if c.dest and idx.is_shield(c.dest):
                out.append(f"SHIELD-LINK  {c.visible} links the Defensive Shield page {c.dest}; a card in the deck "
                           "is the Effect version (work#1492)")
        if pg.block:
            shields = [c for k in range(pg.block[0] + 1, pg.block[1] + 1)
                       if (c := parse_card(k, pg.lines[k])) and c.dest and idx.is_shield(c.dest)]
            # more than a few shields outside is an "all shields" list (decision B): the source put them there
            if len(shields) <= 3:
                out += [f"SHIELD-LINK  {c.visible} is outside the deck on a post-2016 non-GEMP list: check the source "
                        "(no shields box since 16 Nov 2016)" for c in shields]
    for g in pg.groups:
        if g in eff_groups:
            continue
        if g.kind:
            where = "section" if g.level2 else "group"
            out.append(f"LEGACY-OUTSIDE  '{g.header}' {where}: move it to === Outside the deck === "
                       "(decklist_outside_migrate.py)")
    if pg.block:
        s, e = pg.block
        if do.block_layout(pg.lines[s]) == "compact":
            out += _compact_block_warnings(pg.lines[s + 1: e + 1])
        else:
            if s + 1 > e or pg.lines[s + 1] != do.OUTSIDE_INTRO:
                out.append("BLOCK-FORMAT  the line after === Outside the deck === must be " + do.OUTSIDE_INTRO)
            for k in range(s + 1, e + 1):
                m = re.fullmatch(r"'''(.+)'''", pg.lines[k])
                if m and pg.lines[k] not in (do.UNDER_SE_LABEL, do.OTHER_LABEL_CLASSIC):
                    out.append(f"BLOCK-FORMAT  unknown sub-group '{m.group(1)}' (use Under the Starting Effect / "
                               "Other cards outside the deck)")
    out += sev.check(text, event_date or event_date_of(text, title))
    out += vae.lint(text, title, event_date, skip=frozenset(sev.PAGE))   # K&D / AFA: STARTING-EFFECT-VERSION above
    seen = set()
    for m in LINK_RX.finditer(text):
        t = (m.group(1) or m.group(2)).strip()
        if t not in seen and COUNTER_RX.search(t):
            seen.add(t)
            out.append(f"COUNTER-TITLE  [[{t}]]: link the version page by its object title, e.g. "
                       "(PC Errata 2013 card) (work#1506)")
    if _LOGIC is not None:
        out += _LOGIC_CHECK.lint_page(title, text, _LOGIC, event_date)
    return out


def _compact_block_warnings(body: list[str]) -> list[str]:
    """Compact layout (#1493): no intro line (the heading says it), each list group inside a column div, group
    labels Under the Starting Effect / Other, sub-labelled groups on one line ('''Label''': card, card)."""
    out = []
    if do.OUTSIDE_INTRO in body:
        out.append("BLOCK-FORMAT  compact layout: drop the intro line (the heading says it)")
    depth = 0
    for l in body:
        t = l.strip()
        if t.startswith("<div"):
            depth += 1
        elif t == "</div>":
            depth -= 1
        elif re.match(r"^[*#]", t) and depth == 0:
            out.append("BLOCK-FORMAT  compact layout: card list line outside a column div: " + t[:60])
            break
        else:
            # v3: every group is a labelled column block; the labels say why the cards are there
            m = re.fullmatch(r"'''(.+?)'''\s*(?:\(\d+\))?\s*(?:''\(.*?\)'')?", t)
            lab = m.group(1) if m else ""
            if m and not (do.UNDER_RX.match(lab) or lab in ("Other", do.SELF_LABEL, do.ALSO_LABEL)
                          or lab.startswith(do.USED_BY)):
                out.append(f"BLOCK-FORMAT  unknown group label '{lab}' (use Under the Starting Effect / Used by <card>"
                           f" / {do.SELF_LABEL} / {do.ALSO_LABEL})")
        if re.search(r"''\((?:listed in the sheet's [^()]* box|posted with the [^()]*)\)''", t):
            out.append("BLOCK-FORMAT  source note on a card line (drop it): " + t[:60])
    if depth != 0:
        out.append("BLOCK-FORMAT  compact layout: unbalanced <div> in the Outside the deck block")
    return out


def _fetch(title: str) -> str:
    import wiki_api_fetch as waf
    waf.API = "https://swccg.com/wiki/api.php"
    return waf.fetch_raw(title)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page", nargs="?")
    ap.add_argument("--title")
    ap.add_argument("--batch")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--event-date", default="", help="event date (ISO) for STARTING-EFFECT-VERSION")
    ap.add_argument("--event-dates", help="--batch: JSON {page title: event date (ISO)}; default "
                    "decklist_v3/event_dates.json (all eras, decklist_event_dates.py)")
    ap.add_argument("--logic", metavar="CARDS_JSON", help="also run the transcribed-decklist logic checks (LOGIC-*) "
                    "on pages with == Scan ==, using this card data (decklist_logic/cards.py output)")
    ap.add_argument("--logic-universe", metavar="CARDS_JSONL", help="--logic: every card page (cards.jsonl), so "
                    "NO-SUCH-CARD and CARD-AFTER-EVENT see all titles")
    ap.add_argument("--logic-events", metavar="EVENTS_JSON", help="--logic: {event page: {\"date\": ISO}}")
    a = ap.parse_args(argv)
    if a.logic:
        sys.path.insert(0, str(HERE / "decklist_logic"))
        import check as _c  # noqa: E402
        set_logic(_c.LintContext.load(a.logic, a.logic_universe, a.logic_events))
    warned = 0
    if a.batch:
        pages = json.loads(Path(a.batch).read_text(encoding="utf-8"))
        import decklist_event_dates as ded
        dates = ded.load(a.event_dates)
        for t in sorted(pages):
            txt = pages[t]["text"] if isinstance(pages[t], dict) else pages[t]
            for w in lint_decklist(txt, t, dates.get(t, "")):
                print(f"{t}\t{w}")
                warned += 1
    else:
        txt = Path(a.page).read_text(encoding="utf-8") if a.page else _fetch(a.title)
        for w in lint_decklist(txt, a.title or "", a.event_date):
            print("WARN     DECKLIST " + w)
            warned += 1
        print(f"{warned} decklist warning(s)")
    return 1 if (a.strict and warned) else 0


if __name__ == "__main__":
    sys.exit(main())
