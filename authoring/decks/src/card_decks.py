#!/usr/bin/env python3
"""The "Decks" section of the card pages (swccg-guild/work#1779): what the data pages of Template:Card decks should say, and which of them
have to be written. ../publish_card_decks.py uses it on the server; run by hand it only writes files, to look at. See ../CARD-DECKS.md.

  DECKS_DIR=index CH_DATA=index/cards python3 card_decks.py --ids ids.json --gemp /opt/gemp-swccg --out DIR [--now now.json] [--all]

--ids   {card article: page id} of the wiki that is written to
--now   {data page number: its text today}; without it every page is new
--others  also a line on versions that no list names while another version of the card is played
--all   write every page that differs; else only pages with a noticeable change (see worth())
Writes DIR/data-N.wiki, DIR/plan.json (what changes and why) and the templates. Changes nothing on the wiki.

A card article transcludes one data page only: number = page id modulo PAGES. The row has the finished lines of the five decks, so an
update of one data page makes the wiki rebuild about 29 card pages and no others. Rows go by page id: a renamed card keeps its row.
"""
import argparse, collections, json, re, sys
from pathlib import Path
import block, gtitle
from cards import CARD, PG, FM

PAGES = 512
TEMPLATE = "Template:Card decks/data/"


def row(page, titles):
    r = block.ROWS[page]
    v = ["n=%d" % r["n"], "from=%s" % r["y1"]]
    if r["y2"] != r["y1"]:
        v.append("to=%s" % r["y2"])
    if r["all"] != r["n"]:
        v.append("all=%d" % r["all"])
    v += ["%d=%s" % (k, block.line(block.USED[i])) for k, i in enumerate(r["decks"], 1)]
    side = CARD[page].get("side")
    t = gtitle.gemp_title(page, side, titles) if r["all"] > 5 else None
    if t and side in ("Light", "Dark"):
        v += ["title=" + t, "side=" + side.upper()]
    return "{{Card decks|" + "|".join(v) + "}}"


def other_row(page, titles):
    """A version that no list names, of a card that is played: one line and the link"""
    side = CARD[page].get("side"); t = gtitle.gemp_title(page, side, titles)
    return "{{Card decks|n=0|all=%d%s}}" % (len(FM[CARD[page]["fam"]]["decks"]), "|title=%s|side=%s" % (t, side.upper()) if t and side in ("Light", "Dark") else "")


def read(text):
    """{page id: row} of a data page"""
    return {int(m[1]): m[2] for m in re.finditer(r"^\|(\d+)=(.*)$", text or "", re.M)}


def fields(row):
    n = re.search(r"\|n=(\d+)", row)
    lines = re.findall(r"\|[1-5]=(.*?)(?=\|(?:[1-5]|title|side|all|n)=|\}\}$)", row)
    return int(n[1]) if n else 0, lines, re.findall(r"\|(?:from|to|title|side)=[^|}]*", row)


def worth(old, new):
    """Why a reader would notice the difference between two rows, or None. A number that changed by a tenth or less waits, unless it is 5 or below."""
    if old == new:
        return None
    if not old or not new:
        return "new" if new else "gone"
    a, b = fields(old), fields(new)
    if a[1] != b[1]:
        return "decks"
    if a[2] != b[2]:
        return "years or link"
    return "count" if abs(a[0] - b[0]) > (0 if a[0] <= 5 else 0.1 * a[0]) else None


def page_text(rows):
    return ("<includeonly>{{#switch:{{PAGEID}}\n" + "\n".join("|%d=%s" % z for z in sorted(rows.items())) + "\n|#default=}}</includeonly>"
            "<noinclude>Numbers and decks for the [[Template:Card decks|Decks section]] of card pages, by page number. A program writes this page; changes by hand are lost.</noinclude>")


CARD_DECKS = """<includeonly><nowiki />
<h2>Decks</h2>
{{#ifeq:{{{n}}}|0|No decklist on this wiki names this version. Other versions of the card are in '''{{formatnum:{{{all}}}}}''' [[Decklists|{{#ifeq:{{{all}}}|1|decklist|decklists}}]].|This card is in '''{{formatnum:{{{n}}}}}''' [[Decklists|{{#ifeq:{{{n}}}|1|decklist|decklists}}]] on this wiki, {{#if:{{{to|}}}|from {{{from}}} to {{{to}}}|{{#ifeq:{{{n}}}|1|from|all from}} {{{from}}}}}{{#if:{{{all|}}}|&#32;({{formatnum:{{{all}}}}} counting its other versions)}}.{{#ifexpr:{{{n}}}>5|&#32;Among them:}}
* {{{1}}}}}{{#if:{{{2|}}}|
* {{{2}}}}}{{#if:{{{3|}}}|
* {{{3}}}}}{{#if:{{{4|}}}|
* {{{4}}}}}{{#if:{{{5|}}}|
* {{{5}}}}}{{#if:{{{title|}}}|<nowiki />

[https://swccg.com/play/decks.html?card={{urlencode:{{{title}}}}}&side={{{side}}}&kind=wiki All decks with any version of this card]}}
</includeonly><noinclude>The Decks section of a card page. [[Template:Card]] shows it after Rulings, from the data pages <code>Template:Card decks/data/0</code> to <code>/511</code>.</noinclude>"""
PATCH = "{{#ifeq:{{{decks|}}}|none||{{Card decks/data/{{#expr:{{PAGEID}} mod %d}}}}}}" % PAGES


def gone(old, known):
    """The deck page that a row names and the index no longer has: renamed, deleted or on hold. None when all are there."""
    for l in fields(old)[1]:
        m = re.match(r"\[\[([^|\]]+)", l)
        if m and m[1] not in known:
            return m[1]


def wanted(ids, titles, others=True):
    """({data page number: {page id: row}}, cards that have decks and are not on this wiki)"""
    want = collections.defaultdict(dict); lost = []
    if others:
        for p, c in CARD.items():
            if p not in PG and c["fam"] in FM and p in ids:
                want[ids[p] % PAGES][ids[p]] = other_row(p, titles)
    for p in block.ROWS:
        (want[ids[p] % PAGES].__setitem__(ids[p], row(p, titles)) if p in ids else lost.append(p))
    return want, lost


def plan(want, now, mode, known=()):
    """{data page number: (new text, {page id: why})}. now: {number: text today}. mode: "all" every page that differs, "weekly" the pages with
    a noticeable change, "nightly" only the pages that name a deck which is gone."""
    out = {}
    for k in range(PAGES):
        new, old, text = want.get(k, {}), read(now.get(k)), page_text(want.get(k, {}))
        if text.strip() == now.get(k, "").strip():
            continue
        if mode == "nightly":
            why = {i: "deck gone" for i, r in old.items() if gone(r, known)}
        else:
            why = {i: r for i, r in ((i, worth(old.get(i), new.get(i))) for i in set(old) | set(new)) if r}
        if why or mode == "all" or (k not in now and mode == "weekly"):
            out[k] = (text, why)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", required=True); ap.add_argument("--gemp", required=True); ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--now"); ap.add_argument("--all", action="store_true"); ap.add_argument("--others", action="store_true")
    a = ap.parse_args()
    ids = json.load(open(a.ids)); now = {int(k): t for k, t in json.load(open(a.now)).items()} if a.now else {}
    titles = gtitle.titles(a.gemp)
    if len(titles) < 3000:
        sys.exit("only %d card titles in %s" % (len(titles), a.gemp))
    want, lost = wanted(ids, titles, a.others)
    todo = plan(want, now, "all" if a.all else "weekly")
    a.out.mkdir(parents=True, exist_ok=True)
    for k, (t, _) in todo.items():
        (a.out / ("data-%d.wiki" % k)).write_text(t, encoding="utf-8")
    json.dump({k: w for k, (_, w) in todo.items()}, open(a.out / "plan.json", "w"))
    (a.out / "Card_decks.wiki").write_text(CARD_DECKS, encoding="utf-8"); (a.out / "PATCH.txt").write_text(PATCH, encoding="utf-8")
    sizes = [len(page_text(want.get(k, {})).encode()) for k in range(PAGES)]
    print("cards with decks %d, of them not on this wiki %d; data pages to write %d of %d; largest %d bytes, together %d; %s" % (
        len(block.ROWS), len(lost), len(todo), PAGES, max(sizes), sum(sizes), dict(collections.Counter(r for _, w in todo.values() for r in w.values()))))


if __name__ == "__main__":
    main()
