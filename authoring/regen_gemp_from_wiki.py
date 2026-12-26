#!/usr/bin/env python3
"""Regenerate GEMP importable decklists from the LIVE deck pages, through gemp_map.

Works on any deck page that has a `* '''GEMP Importable deck:''' [[Media:NAME.txt|Download]]` line, whoever made it
(DeckTech, GPN, tournament dests). Reads the page's `== Decklist ==` CardLink rows and its Side / Format, resolves each
wiki title to a swccg-gemp blueprint id, writes NAME.txt, and compares it to the file on the wiki.

  python3 regen_gemp_from_wiki.py --category "Game Players Network" --out regen-gpn
  python3 regen_gemp_from_wiki.py --titles-file titles.txt --out regen-x

Output dir: NAME.txt files that differ from the wiki, pages/*.wiki for pages whose GEMP line changes, a TSV for
wiki_api_apply (pages), and report.tsv (one row per page: title, file, status, omitted, changed ids).
Rules:
  * The deck part goes in `<card>`; Defensive Shields and every other card outside the deck (in-table Defensive
    Shield block, `== Defensive Shields ==`, #1415 `=== Outside the deck ===`) go in `<cardOutsideDeck>` with the
    shield's own blueprint, from the card article's gemp_id when it has one (gemp_outside.py, #1486).
  * In a "Premiere - Original VS*" deck a "(V)" title is an Original Virtual slip: left out (swccg-gemp has not coded the
    Original Virtual cards yet; mapping it would land on a PC "(V)" or printed card).
  * Each row is the version the deck page links (gemp_version.py, #1486): the version page's |gemp_id=, then
    |card_uid= (text-state classes such as 1_19o / 110_12o and blueprintMapping aliases count), checked against the
    class's game text; else a class with the version's text; else the nearest card of the same title and line stands
    in and a comment line names the version played (the stand-ins are the swccg-gemp coding
    backlog). picks.tsv lists every row's pick. Text-state ids are legal in Anything Goes only.
  * Only ids swccg-gemp has go in the file; the rest are named in the GEMP line "(omits …: not in GEMP)".
  * A card of the other side (posted in error) is left out and named "(leaves out …: Light card in a Dark list, as posted)".
  * --texts-json: locally fixed page texts (e.g. wrong-side row fixes) are used, and written to pages/, instead of the live text.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from collections import Counter
import urllib.parse
import urllib.request
from pathlib import Path

import gemp_importable as gi
import gemp_map
import gemp_outside as go
import gemp_version as gv

# wiki.swccg.com/api.php answers 308; urllib does not re-send a POST across a 308, so use the canonical endpoint (#1486)
API = "https://swccg.com/wiki/api.php"
GEMP_LINE = re.compile(r"^\* '''GEMP Importable deck:''' \[\[Media:([^|\]]+?)\s*\|Download\]\].*$", re.M)


def api(**k):
    k.update(format="json", formatversion=2)
    for i in range(4):
        try:
            data = urllib.parse.urlencode(k).encode()
            return json.load(urllib.request.urlopen(urllib.request.Request(API, data=data), timeout=60))
        except Exception:
            if i == 3:
                raise
            time.sleep(2 + 3 * i)


def category_titles(cat: str) -> list[str]:
    out, cont = [], {}
    while True:
        r = api(action="query", list="categorymembers", cmtitle="Category:" + cat, cmlimit=500, cmnamespace=0, **cont)
        out += [m["title"] for m in r["query"]["categorymembers"]]
        if "continue" not in r:
            return out
        cont = r["continue"]


def page_texts(titles: list[str]) -> dict[str, str]:
    out = {}
    for i in range(0, len(titles), 50):
        r = api(action="query", titles="|".join(titles[i:i + 50]), prop="revisions", rvprop="content", rvslots="main")
        for p in r["query"]["pages"]:
            if p.get("revisions"):
                out[p["title"]] = p["revisions"][0]["slots"]["main"]["content"]
    return out


def file_sha1(names: list[str]) -> dict[str, str | None]:
    out = {}
    for i in range(0, len(names), 50):
        r = api(action="query", titles="|".join("File:" + n for n in names[i:i + 50]), prop="imageinfo", iiprop="sha1")
        norm = {n["to"]: n["from"] for n in r["query"].get("normalized", [])}
        for p in r["query"]["pages"]:
            t = norm.get(p["title"], p["title"])[5:]
            out[t] = (p.get("imageinfo") or [{}])[0].get("sha1")
    return out


def live_file(name: str) -> str:
    r = api(action="query", titles="File:" + name, prop="imageinfo", iiprop="url")
    ii = r["query"]["pages"][0].get("imageinfo")
    return urllib.request.urlopen(ii[0]["url"], timeout=60).read().decode("utf-8", "replace") if ii else ""


def decklist_rows(text: str) -> list[tuple[int, str]]:
    m = re.search(r"^== Decklist ==\s*$(.*?)(?=^== (?!Decklist))", text, re.M | re.S)
    body = m.group(1) if m else ""
    rows = []
    for q, title, _hint in gi.parse_wiki_cards(body):
        rows.append((q, title))
    return rows


def side_of(text: str) -> str | None:
    # "[[Light]]", "[[Dark Side|Dark]]" (tournament dests) or plain "Dark"
    m = re.search(r"^\* '''Side:'''\s*(?:\[\[)?(?:(?:Light|Dark) Side\|)?(Light|Dark)\b", text, re.M)
    return m.group(1) if m else None


def format_of(text: str) -> str:
    m = re.search(r"^\* '''Format:''' \[\[([^\]|]+)", text, re.M)
    return m.group(1) if m else ""


def article_pages(titles: list[str]) -> dict[str, tuple[str, dict[str, str]]]:
    """Linked title -> (version page title, its {{Card}} infobox fields), redirects followed (#1486)."""
    out: dict[str, tuple[str, dict[str, str]]] = {}
    titles = sorted(set(titles))
    for i in range(0, len(titles), 50):
        b = titles[i:i + 50]
        r = api(action="query", titles="|".join(b), prop="revisions", rvprop="content", rvslots="main", redirects=1)
        q = r["query"]
        norm = {x["from"]: x["to"] for x in q.get("normalized", [])}
        red = {x["from"]: x["to"] for x in q.get("redirects", [])}
        pages = {p["title"]: p for p in q["pages"]}
        for t in b:
            n = norm.get(t, t)
            n = red.get(n, n)
            x = ((pages.get(n) or {}).get("revisions") or [{}])[0].get("slots", {}).get("main", {}).get("content", "")
            if re.search(r"\{\{Card\s*\n", x or ""):
                out[t] = (n, gv.infobox(x))
    return out


def article_ids(titles: list[str], pages: dict | None = None) -> dict[str, str]:
    """Wiki card article -> its infobox `|gemp_id=`, else its `|card_uid=` (redirects followed; #1486)."""
    pages = article_pages(titles) if pages is None else pages
    out = {}
    for t, (_, f) in pages.items():
        ids = gv.ids_of(f)
        if ids:
            out[t] = ids[0]
    return out


def card_titles(text: str) -> list[str]:
    parts = go.split_decklist(text)
    return [r.title + (" (Dark)" if r.hint else "") for r in parts.deck + parts.outside]


def build(text: str, ids: dict[str, str] | None = None, pages: dict | None = None,
          log: list | None = None) -> tuple[str | None, list[str], list[str]]:
    """Deck part -> `<card>`; shields and other outside-the-deck cards -> `<cardOutsideDeck>` (#1486).

    `pages` (article_pages): linked title -> (version page, infobox). Each row is written as the version the page
    links (gemp_version.pick: the page's id, then a class with the version's text; else the nearest card of the same
    title and line plus a comment line naming the version played). Without page data, a version GEMP lacks gets the
    current card of its title (stand_in) and the same comment. `log` collects (row, page, id, how, own)."""
    side, fmt = side_of(text), format_of(text)
    if not side:
        return None, [], ["no Side"]
    original_vs = "Original VS" in fmt
    parts = go.split_decklist(text)
    cards, outside, omitted, wrong, notes = [], [], [], [], []
    side_u = "LIGHT" if side.upper() in {"LS", "LIGHT"} else "DARK"
    for r in parts.deck + parts.outside:
        t = r.title.replace("•", "").strip()
        key = r.title + (" (Dark)" if r.hint else "")
        card = go.article_card(key, side, ids)  # the card article's own |gemp_id= / |card_uid= (swccg-card-identity)
        if not card and "(Virtual Set" in t:
            card = go.ovs_lookup(t, side)  # Virtual Original slips: GEMP sets 1100-1117
        ovs = (original_vs and re.search(r"\(V\)", t)) or "(Virtual Set" in t
        if card or ovs:
            pass  # an Original Virtual slip is never resolved by title (it would land on a PC "(V)" or printed card)
        elif r.group == "deck":
            card = go.resolve_deck_card(key, side, ids, r.label)
            if not card and r.hint:
                card = go.resolve_deck_card(t, side, ids, r.label)
        else:
            card = go.resolve_outside(key, side, r.group, ids)
            if not card and r.hint:
                card = go.resolve_outside(t, side, r.group, ids)
        if card and r.group == "deck" and not go.article_card(key, side, ids):
            card = go.prefer_image_printing(card, r.image, t)
        info = (pages or {}).get(key) or (pages or {}).get(r.title) or (pages or {}).get(t)
        how = None
        if info:
            cur = card["cardId"] if card and gemp_map.in_target(card["cardId"]) else None
            if not card and ovs and r.group == "deck" and gv.page_line(info[0], info[1], gv.ids_of(info[1])) == "M":
                # "X (Virtual Set 0) (PC Errata 2022 card)" is a Virtual Modern page, not an Original Virtual slip:
                # give the pick the title resolver's card, or it finds no card of the title (#1790)
                c2 = go.resolve_deck_card(key, side, ids, r.label)
                cur = c2["cardId"] if c2 and gemp_map.in_target(c2["cardId"]) else None
            p = gv.pick(info[0], info[1], side, cur)
            new = go.card_by_id(p.card_id, side, t) if p.card_id and gemp_map.in_target(p.card_id) else None
            theirs = bool(new) and (new.get("side") or "").upper() not in ("", side_u)
            if theirs:
                new = None  # the page is the other side's card: the wrong-side handling below names it
            if new and go.is_shield(card) and not go.is_shield(new):
                new = None  # a shield row linked to the same-title Effect page: keep the shield (#1486)
            if new:
                card, how = new, p.how
                if p.note:
                    notes.append(p.note)
            elif p.card_id is None and cur and not go.is_shield(card):
                card, how = None, p.how  # only cards of another line (other cards) carry this title
            if theirs and card and r.group == "deck" and t.startswith("Hoth: Main Power Generators"):
                # Imperial Occupation (V) puts the Light Side's Main Power Generators into a Dark deck. GEMP's decks hold only
                # their own side's cards, so this side's card of the title stands in, and the file says so (#1863). Any other
                # card of the other side is a wrong or missing link on the page, and nothing to tell the player about.
                notes.append(f"{t} ({'Light' if side_u == 'DARK' else 'Dark'} Side) played: GEMP has no card with its text; "
                             f"{card['cardId']} ({gemp_map.db_title(card['cardId']) or card['title']}) stands in")
            if log is not None:
                log.append((key, info[0], card["cardId"] if card else None, how or "resolver", p.own))
        other = "Light" if side == "Dark" else "Dark"
        if not card and ((info and (info[1].get("side") or "").strip().lower() == other.lower())
                         or (not info and go.resolve_title(t, other))):
            wrong.append(t)  # a card of the other side, as posted: GEMP cannot hold it in this deck
            continue
        if (not card or not gemp_map.in_target(card["cardId"])) and not info:
            card = go.stand_in(t, side)  # the version has no GEMP card; never leave it out
            if card:
                notes.append(f"{t} played: GEMP has no card for this version; {card['cardId']} "
                             f"({gemp_map.db_title(card['cardId']) or card['title']}) stands in")
        if not card or not gemp_map.in_target(card["cardId"]):
            omitted.append(t)
            continue
        card = {**card, "title": gemp_map.db_title(gemp_map.bare_id(card["cardId"]))
                or gemp_map.db_title(gemp_map.alias_target(card["cardId"]) or "") or card["title"]}
        (cards if r.group == "deck" else outside).extend([card] * r.qty)
    omitted = list(dict.fromkeys(omitted))
    if wrong:
        omitted.append(("wrong", list(dict.fromkeys(wrong)), side))
    if not cards:
        return None, omitted, ["no importable cards"]
    return go.xml_lines(cards, outside, notes), omitted, []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--category")
    ap.add_argument("--titles-file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--texts-json", help="JSON {title: wikitext} of locally fixed pages to use instead of the live text")
    a = ap.parse_args()
    titles = category_titles(a.category) if a.category else [l.strip() for l in open(a.titles_file) if l.strip()]
    out = Path(a.out)
    (out / "files").mkdir(parents=True, exist_ok=True)
    (out / "pages").mkdir(exist_ok=True)
    texts = page_texts(titles)
    texts_live = dict(texts)
    if a.texts_json:  # local fixed page texts override the live ones (e.g. wrong-side row fixes)
        texts.update({k: v for k, v in json.load(open(a.texts_json, encoding="utf-8")).items() if k in texts})
    have = {t: GEMP_LINE.search(x) for t, x in texts.items()}
    names = [m.group(1).strip() for m in have.values() if m]
    shas = file_sha1(names)
    pages = article_pages([o for x in texts.values() for o in card_titles(x)])
    ids = article_ids([], pages)
    rep, tsv, picks = [], [], {}
    for t, x in sorted(texts.items()):
        m = have[t]
        if not m:
            continue
        fn = m.group(1).strip()
        xml, omitted, err = build(x, ids, pages, picks.setdefault(t, []))
        if err:
            rep.append([t, fn, "skip: " + "; ".join(err), ", ".join(o for o in omitted if isinstance(o, str))])
            continue
        data = xml.encode("utf-8")
        file_changed = hashlib.sha1(data).hexdigest() != shas.get(fn)
        if file_changed and shas.get(fn):  # same cards in another order or title spelling is not worth a re-upload
            file_changed = Counter(re.findall(r'<(card|cardOutsideDeck) blueprintId="([^"]+)"', live_file(fn))) != Counter(
                re.findall(r'<(card|cardOutsideDeck) blueprintId="([^"]+)"', xml))
        if file_changed:
            (out / "files" / fn).write_bytes(data)
        line = m.group(0)[: m.group(0).index("|Download]]") + len("|Download]]")]  # keep the page's own link text
        wrong = [o for o in omitted if isinstance(o, tuple)]
        plain = [o for o in omitted if not isinstance(o, tuple)]
        if plain:
            line += " (omits " + ", ".join(plain) + ": not in GEMP)"
        for _, ws, side in wrong:
            other = "Light" if side == "Dark" else "Dark"
            line += f" (leaves out {', '.join(ws)}: {other} {'card' if len(ws) == 1 else 'cards'} in a {side} list, as posted)"
        mo = re.search(r"\(omits (.*?): (?:no GEMP blueprint|not in GEMP)\)", m.group(0))
        if not wrong and set((mo.group(1).split(", ") if mo else [])) == set(plain) and "(leaves out" not in m.group(0):
            line = m.group(0)  # same omissions: leave the page alone
        omitted = plain + [w for _, ws, _ in wrong for w in ws]
        new = x[:m.start()] + line + x[m.end():]
        page_changed = new != texts_live.get(t, x)
        if page_changed:
            p = out / "pages" / (re.sub(r'[\\/:*?"<>|]', "_", t.replace(" ", "_")) + ".wiki")
            p.write_text(new, encoding="utf-8")
            tsv.append(f"{t}\tpages/{p.name}\n")
        rep.append([t, fn, ("file+page" if file_changed and page_changed else "file" if file_changed else
                            "page" if page_changed else "same"), ", ".join(omitted)])
    (out / f"{out.name}.tsv").write_text("".join(tsv), encoding="utf-8")
    with (out / "picks.tsv").open("w", encoding="utf-8", newline="") as fh:  # one row per linked version and deck
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["page", "row", "version_page", "blueprint", "how", "own_gemp_card"])
        for t, rows in sorted(picks.items()):
            for row in dict.fromkeys(rows):
                w.writerow([t, *row])
    with (out / "report.tsv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["page", "file", "status", "omitted"])
        w.writerows(rep)

    print(Counter(r[2].split(":")[0] for r in rep), "pages", len(texts), "with GEMP line", len(names))
    return 0


if __name__ == "__main__":
    sys.exit(main())
