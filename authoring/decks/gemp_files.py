#!/usr/bin/env python3
"""A GEMP deck file for every complete wiki deck that has no uploaded one (swccg-guild/work#1797).

  GEMP_FORK=/opt/gemp-swccg python3 gemp_files.py --work WORK --out OUT --hold-local FILE [--gap 1.0]

Reads the wiki (only the pages that changed since the last run), writes nothing to it. OUT is what the web server
hands out:
  OUT/deck-<page id>.txt   the deck, as GEMP imports it; the page id keeps the address when a page is renamed
  OUT/index/<id mod 64>.json   {"<page id>": "<name>"}: which decks have a file, for the button on the wiki page
WORK keeps the page copies and report.tsv (page, file, state, counts, cards left out).

What gets a file: a page of Category:Decklists with a card list and a side. Not: a page with an uploaded importable, a
page of known cards only, a page that a hold list names (gemp_files_hold.txt here, and the list of --hold-local, which
is kept on the server and must exist). Pages on a hold list are in no output, report.tsv included. The cards come from the shared converter
(regen_gemp_from_wiki.build): the version the page links, a named stand-in when GEMP lacks that version. Comment lines:
  deck: NAME / page: ADDRESS / "X played: GEMP has no card ...; ID (Y) stands in"
  missing: 2x TITLE     GEMP has no card for a line the page links
  not identified: 1x WORDS     a line nobody could read, as written on the page
  other side: 1x TITLE     a card of the other side, as the player listed it

--images FOLDER (the wiki's image folder on this machine) also compares the uploaded files with their pages. A page that
was corrected after the upload has an old file. Those are listed in report.tsv and nothing is done to them:
  uploaded: differs     the cards are not those the converter gives for the page today; "left out" says which
  uploaded: no file / uploaded: not readable
Players' own exports are not made from the page, so they are only counted.
"""
from __future__ import annotations

import argparse, collections, gzip, hashlib, html, json, os, re, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
API = "https://swccg.com/wiki/api.php"
UPLOADED = re.compile(r"^\* '''GEMP Importable deck:''' \[\[Media:\s*([^|\]\s][^|\]]*)", re.M)
# The first upload comment of a deck file that is a player's own export from GEMP: it is the source, not made from the page.
EXPORT = re.compile(r"GEMP import (?:20|from )|20\d\d (?:Vegas/Morristown|Vegas|Morristown) GEMP|GEMP xml saved as \.txt|GEMP importable deck file for 2026 European Championship")
SHARDS = 64
GAP = 1.0


def api(**k):
    k.update(format="json", formatversion=2)
    for i in range(6):
        try:
            time.sleep(GAP)
            rq = urllib.request.Request(API, data=urllib.parse.urlencode(k).encode(), headers={"User-Agent": "swccg-deck-files/1.0"})
            r = json.load(urllib.request.urlopen(rq, timeout=90))
            if "error" not in r:
                return r
            err = r["error"]
        except Exception as e:
            err = e
        time.sleep(5 * (i + 1))
    raise SystemExit("wiki does not answer: %s" % err)


def load(p):
    return json.load(gzip.open(p, "rt")) if p.exists() else {}


def store(p, o):
    t = p.with_suffix(".tmp")
    with gzip.open(t, "wt") as f:
        json.dump(o, f)
    os.replace(t, p)


def refresh_decks(decks):
    """{page id: [title, revision, text]} of Category:Decklists."""
    now, cont = {}, {}
    while True:
        r = api(action="query", generator="categorymembers", gcmtitle="Category:Decklists", gcmnamespace=0, gcmlimit=500, prop="info", **cont)
        for p in r.get("query", {}).get("pages", []):
            now[str(p["pageid"])] = (p["title"], p["lastrevid"])
        if "continue" not in r:
            break
        cont = r["continue"]
    if len(now) < 0.9 * len(decks):
        raise SystemExit("only %d deck pages, %d last time: stopped" % (len(now), len(decks)))
    new = [i for i, (t, v) in now.items() if i not in decks or decks[i][1] != v or decks[i][0] != t]
    out = {i: decks[i] for i in now if i in decks and i not in new}
    for k in range(0, len(new), 50):
        for p in api(action="query", pageids="|".join(new[k:k + 50]), prop="revisions", rvprop="content|ids", rvslots="main")["query"]["pages"]:
            if p.get("revisions"):
                v = p["revisions"][0]
                out[str(p["pageid"])] = [p["title"], v["revid"], v["slots"]["main"]["content"]]
    return out, len(new)


def refresh_cards(cards, titles, G):
    """{linked title: [version page, infobox fields, revision]}; a title that is no card page is kept with an empty box."""
    old, titles = cards, sorted(titles)
    out, todo = {}, []
    for k in range(0, len(titles), 50):
        b = titles[k:k + 50]
        q = api(action="query", titles="|".join(b), prop="info", redirects=1)["query"]
        n = {x["from"]: x["to"] for x in q.get("normalized", [])}
        d = {x["from"]: x["to"] for x in q.get("redirects", [])}
        rev = {p["title"]: p.get("lastrevid", 0) for p in q.get("pages", [])}
        for t in b:
            p = d.get(n.get(t, t), n.get(t, t))
            if t in old and old[t][0] == p and old[t][2] == rev.get(p, 0):
                out[t] = old[t]
            else:
                todo.append((t, p, rev.get(p, 0)))
    got = G.article_pages([t for t, _, _ in todo]) if todo else {}
    for t, p, v in todo:
        out[t] = [got[t][0], got[t][1], v] if t in got else [p, {}, v]
    return out, len(todo)


# ---- one deck ----
EVENT = [("World Championship", "Worlds"), ("Match Play Championship", "MPC"), ("Texas Mini Worlds", "TMW"), ("State Championship", "States"),
         ("National Championship", "Nationals"), ("European Championship", "Euros"), ("Continental Championship", "Continentals")]


def read_hold(path, need=False):
    """(page ids, patterns): a line is a page id or a regular expression for the page title; # starts a comment."""
    try:
        lines = [l.split("#")[0].strip() for l in path.read_text("utf-8").splitlines()]
    except OSError as e:
        raise SystemExit("hold list not readable, nothing made: %s" % e)
    lines = [l for l in lines if l]
    if need and not lines:
        raise SystemExit("hold list is empty, nothing made: %s" % path)
    return {l for l in lines if l.isdigit()}, [re.compile(l, re.I) for l in lines if not l.isdigit()]


def holds(local):
    """held(page id, title) for the list here and the one kept on this machine"""
    lists = [read_hold(HERE / "gemp_files_hold.txt"), read_hold(local, need=True)]
    return lambda i, t: any(i in ids or any(h.search(t) for h in rx) for ids, rx in lists)


def lead_side(t, x):
    m = re.search(r"\b(?:was|is) (?:the|a) (?:\[\[)?(Light|Dark) Side", x[:3000])
    n = re.search(r" (LS|DS)( |$)", t)
    s = {"LS": "Light", "DS": "Dark"}[n[1]] if n else None
    if m and s and m[1] != s:
        return None
    return m[1] if m else s


def file_name(t, x, side, gi, field, arch_of):
    f = re.sub(r"( Sealed Deck)?( \([^)]*\))*$", "", field(x, "Format"))  # Premiere - Endor (from the card pool)
    f = gi.FORMAT_ABBR.get(f) or f.replace("Premiere - ", "P").replace("Virtual Block ", "VB").replace("Original VS", "OVS")
    f = f if len(f) <= 8 else f.split()[0]
    start = [z for z in (field(x, "Starting " + k).split(" / ")[0] for k in ("Card", "Interrupt", "Effect")) if re.search(r"\w", z)]
    a = gi.archetype_from_info({"Starting Card": start[0] if start else ""})
    a = re.sub(r" \((V|Virtual [^)]*|PC [^)]*|Decipher Errata[^)]*|Light|Dark|Original)\)", "", a).strip()
    a = gi.ARCHETYPE_ABBR.get(a) or arch_of(a) or a
    who = re.search(r"played by \[\[(?:[^\]|]*\|)?([^\]|]+)\]\]", x) or re.search(r"\* '''Player:'''\s*\[?\[?(?:[^\]|\n]*\|)?([^\]|\n]+)", x)
    y = re.match(r"(\d{4}) (.+)$", t)
    ev = re.search(r"\[\[(\d{4}) ([^\]|]+)", x[:1500])
    e = ev[2] if ev else ""
    for p, q in EVENT:
        e = e.replace(p, q)
    n = gi.deck_name(f, a, re.sub(r" \([^)]*\)$", "", who[1]) if who else "", side, y[1] if y else "", e)
    n = gi.ascii_name(n)
    return re.sub(r"^[^A-Za-z0-9]+", "", re.sub(r"[^A-Za-z0-9 _!&'()+,.~-]", "", n).replace("..", ".")).strip(" .") or "Wiki deck"


PLAYED = re.compile(r"^    <!-- (.+?) played: GEMP has no card with its text; (\S+) \(.*-->\n", re.M)


def quiet(xml, pages):
    """Drop the stand-in line of a card that is GEMP's own class for that page: only the wording of the text differs.
    An errata page keeps it: there the class can have the text before the change."""
    import gemp_version as gv
    own = {}
    for v, f in pages.values():
        own.setdefault(v, f)

    def f(m):
        t = html.unescape(m[1])
        return "" if "Errata" not in t and t in own and m[2] in gv.ids_of(own[t]) else m[0]
    return PLAYED.sub(f, xml)


def other_card(xml, pages):
    """Stand-ins that are another card (Coruscant (V) in a Light list -> Coruscant: Senate Landing Platform): out of the
    file again, and named as missing. A renamed card (Yane for Yané) or a near text stays."""
    import gemp_version as gv
    n = lambda s: re.sub(r"[^a-z0-9]", "", gi_ascii(re.sub(r"\([^)]*\)", "", s)).lower())
    own, gone = {v: f for v, f in pages.values()}, []
    for m in list(PLAYED.finditer(xml)):
        t, b = html.unescape(m[1]), re.search(r"; \S+ \((.*?)\) stands in", m[0])
        if b and b[1] != "?" and n(t) != n(html.unescape(b[1])) and (gv.text_ratio(gv.page_text(own.get(t, {})), m[2]) or 0) < 0.5:
            xml, k = re.subn(r'    <card(?:OutsideDeck)? blueprintId="%s" [^\n]*\n' % re.escape(m[2]), "", xml.replace(m[0], ""))
            gone.append((t, k))
    return xml, gone


def gi_ascii(s):
    import gemp_importable as gi
    return gi.ascii_name(s)


def make(i, t, x, G, pages, ids, field, arch_of):
    """(file text or None, name, state, info)"""
    side = G.side_of(x)
    if not side:
        side = lead_side(t, x)
        if not side:
            return None, "", "no side", {}
        x = "* '''Side:''' %s\n%s" % (side, x)
    if re.search(r"^== *Known cards|^\* '''Known cards:'''", x, re.M | re.I):
        return None, "", "known cards only", {}
    xml, omitted, err = G.build(x, ids, pages, [])
    if err:
        return None, "", err[0], {}
    xml = quiet(xml, pages)
    parts = G.go.split_decklist(x)
    deck, out = sum(r.qty for r in parts.deck), sum(r.qty for r in parts.outside)
    if deck < 40 and not (deck >= 30 and "Training Deck" in t):  # Rookie training decks have 30 cards
        return None, "", "fewer than 40 cards", {"page": [deck, out]}
    plain = {o for o in omitted if isinstance(o, str)}
    wrong = {w for o in omitted if not isinstance(o, str) for w in o[1]}  # cards of the other side, as posted
    q, other = collections.Counter(), collections.Counter()
    for r in parts.deck + parts.outside:
        n = r.title.replace("•", "").strip()
        if n in wrong:
            other[n] += r.qty
        elif n in plain:
            q[(n, bool((pages.get(r.title) or pages.get(n) or pages.get(r.title + " (Dark)"))))] += r.qty
    xml, gone = other_card(xml, pages)
    for w, k in gone:
        q[(w, True)] += k
    # a card of the other side that the player listed: GEMP can't hold it in this deck
    cl = G.gv.classes()
    for m in re.finditer(r'    <card(?:OutsideDeck)? blueprintId="([^"]+)" [^\n]* title="([^"]*)"/>\n', xml):
        c = cl.get(G.gv.class_of(m[1].rstrip("^*~")) or "")
        if c and c["side"] and c["side"] != side:
            other[html.unescape(m[2])] += 1
            xml = xml.replace(m[0], "", 1)
    name = file_name(t, x, side, G.gi, field, arch_of)
    note = ["deck: " + name, "page: https://swccg.com/wiki/" + urllib.parse.quote(t.replace(" ", "_"), safe="/:',!().;@$*")]
    note += ["%s: %dx %s" % ("missing" if card else "not identified", n, re.sub(r"\s*''\(.*|''|\[\[|\]\]", "", html.unescape(w)).strip()) for (w, card), n in q.items()]
    note += ["other side: %dx %s" % (n, w) for w, n in other.items()]
    xml = xml.replace("<deck>\n", "<deck>\n" + "".join(G.go.xml_comment(z) + "\n" for z in note), 1)
    n1, n2 = len(re.findall(r"<card ", xml)), len(re.findall(r"<cardOutsideDeck ", xml))
    info = {"page": [deck, out], "file": [n1, n2], "left": sorted("%dx %s%s" % (n, w, "" if c else " (not identified)") for (w, c), n in q.items()) + ["%dx %s (other side)" % (n, w) for w, n in other.items()], "side": side}
    return xml, name, "ok" if n1 + n2 + sum(q.values()) + sum(other.values()) == deck + out else "count", info


def first_comments(known):
    """{"files": {deck file: comment of its first upload}, "until": time}, from the wiki's upload log; only what is new."""
    files, k = dict(known.get("files", {})), {"lestart": known["until"]} if known.get("until") else {}
    until, cont = known.get("until"), {}
    while True:
        r = api(action="query", list="logevents", leaction="upload/upload", leprop="title|comment|timestamp", lelimit=500, ledir="newer", **k, **cont)
        for e in r["query"]["logevents"]:
            until = e["timestamp"]
            if e.get("title", "").endswith(".txt"):
                files.setdefault(e["title"].split(":", 1)[1], e.get("comment", ""))
        if "continue" not in r:
            return {"files": files, "until": until}
        cont = r["continue"]


def missing_comments(names):
    """The same from the files themselves, for those the log has no entry of (a file renamed since, or an entry taken out)."""
    out, names = {}, sorted(names)
    for k in range(0, len(names), 20):
        for p in api(action="query", titles="|".join("File:" + n for n in names[k:k + 20]), prop="imageinfo", iiprop="comment", iilimit=50)["query"]["pages"]:
            if p.get("imageinfo"):
                out[p["title"].split(":", 1)[1]] = p["imageinfo"][-1].get("comment", "")
    return out


def image_path(images, name):
    """Where MediaWiki keeps the file, and its title."""
    n = re.sub(r"[ _]+", "_", html.unescape(name).strip())
    n = n[:1].upper() + n[1:]
    h = hashlib.md5(n.encode()).hexdigest()
    return images / h[0] / h[:2] / n, n.replace("_", " ")


def cards_of(xml):
    return collections.Counter(re.findall(r'<(card|cardOutsideDeck) blueprintId="([^"]+)"', xml))


def check_uploaded(decks, images, comments, G, pages, ids, field, arch_of):
    """(report rows, count by state) for the pages with an uploaded file."""
    rep, state = [], collections.Counter()
    for i, (t, _, x) in sorted(decks.items(), key=lambda z: z[1][0]):
        path, name = image_path(images, UPLOADED.search(x)[1])
        left = ""
        if EXPORT.search(comments.get(name, "")):
            st = "player's own export"
        elif not path.is_file():
            st = "no file"
        else:
            have = cards_of(path.read_text("utf-8", "replace"))
            try:
                xml = make(i, t, x, G, pages, ids, field, arch_of)[0]
            except Exception as e:
                xml, left = None, repr(e)
            want = cards_of(xml or "")
            st = "not readable" if not have else "page gives no deck" if xml is None else "same" if have == want else "differs"
            if st == "differs":
                show = lambda c: ", ".join("%dx %s" % (n, b) for (_, b), n in sorted(c.items())) or "none"
                left = "only in the file: %s; only on the page: %s" % (show(have - want), show(want - have))
        state[st] += 1
        if st not in ("same", "player's own export"):
            rep.append([t, i, name, "uploaded: " + st, "", "", left])
    return rep, state


def main():
    global GAP
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--gap", type=float, default=1.0)
    ap.add_argument("--offline", action="store_true", help="use the page copies in WORK as they are")
    ap.add_argument("--images", type=Path, help="also compare the uploaded files in this wiki image folder with their pages")
    ap.add_argument("--hold-local", required=True, type=Path, help="hold list kept on this machine; it must exist and not be empty")
    a = ap.parse_args()
    GAP = a.gap
    held = holds(a.hold_local)
    if not (Path(os.environ.get("GEMP_FORK", "")) / "src").is_dir():
        raise SystemExit("GEMP_FORK is not a swccg-gemp folder")
    os.environ.setdefault("GEMP_UPSTREAM", "/nonexistent")
    import regen_gemp_from_wiki as G
    from gemp_backfill import arch_of, field
    G.api = api
    a.work.mkdir(parents=True, exist_ok=True)
    (a.out / "index").mkdir(parents=True, exist_ok=True)
    decks, cards = load(a.work / "decks.json.gz"), load(a.work / "cards.json.gz")
    if not a.offline:
        decks, n = refresh_decks(decks)
        store(a.work / "decks.json.gz", decks)
        print("deck pages %d, read again %d" % (len(decks), n), flush=True)
    todo = {i: v for i, v in decks.items() if not UPLOADED.search(v[2]) and not held(i, v[0])}
    uploaded = {i: v for i, v in decks.items() if UPLOADED.search(v[2]) and not held(i, v[0])} if a.images else {}
    if a.images and not (a.images / "0").is_dir():
        raise SystemExit("not a wiki image folder: %s" % a.images)
    if not a.offline:
        cards, n = refresh_cards(cards, {c for v in [*todo.values(), *uploaded.values()] for c in G.card_titles(v[2])}, G)
        store(a.work / "cards.json.gz", cards)
        print("card pages %d, read again %d" % (len(cards), n), flush=True)
    pages = {t: (v[0], v[1]) for t, v in cards.items() if v[1]}
    ids = G.article_ids([], pages)
    rep, index, wrote, state = [], collections.defaultdict(dict), 0, collections.Counter()
    for i, (t, _, x) in sorted(todo.items(), key=lambda z: z[1][0]):
        try:
            xml, name, st, info = make(i, t, x, G, pages, ids, field, arch_of)
        except Exception as e:
            xml, name, st, info = None, "", "error %r" % e, {}
        state[st] += 1
        rep.append([t, i, name, st, "%s+%s" % tuple(info.get("page", ["", ""])), "%s+%s" % tuple(info.get("file", ["", ""])), "; ".join(info.get("left", []))])
        if xml is None:
            continue
        index[int(i) % SHARDS][i] = name
        f = a.out / ("deck-%s.txt" % i)
        if not f.exists() or f.read_text("utf-8") != xml:
            tmp = a.out / (".new-%s" % i)
            tmp.write_text(xml, "utf-8")
            os.chmod(tmp, 0o644)
            os.replace(tmp, f)
            wrote += 1
    have = {f.name for f in a.out.glob("deck-*.txt")}
    keep = {"deck-%s.txt" % i for d in index.values() for i in d}
    on_hold = {n for n in have - keep if held(n[5:-4], decks.get(n[5:-4], ("",))[0])}
    for n in on_hold:  # first of all, whatever else is wrong
        (a.out / n).unlink()
    have -= on_hold
    if len(keep) < 0.9 * len(have):
        raise SystemExit("would drop %d of %d files: stopped, index left as it was" % (len(have - keep), len(have)))
    for k in range(SHARDS):
        f = a.out / "index" / ("%d.json" % k)
        s = json.dumps(index[k], ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        if not f.exists() or f.read_text("utf-8") != s:
            tmp = f.with_suffix(".tmp")
            tmp.write_text(s, "utf-8")
            os.chmod(tmp, 0o644)
            os.replace(tmp, f)
    for n in have - keep:  # the page has an uploaded file now, or is no deck any more
        (a.out / n).unlink()
    print("files %d, written %d, dropped %d, states %s" % (len(keep), wrote, len(have - keep), dict(state)), flush=True)
    if uploaded:  # last, so that the files above are out even if this fails
        log = load(a.work / "uploads.json.gz")
        if not a.offline:
            log = first_comments(log)
            names = {image_path(a.images, UPLOADED.search(v[2])[1])[1] for v in uploaded.values()} - log["files"].keys()
            log["files"].update(missing_comments({n for n in names if not re.search(r"[][{}<>#|]", n)}))
            store(a.work / "uploads.json.gz", log)
        more, state = check_uploaded(uploaded, a.images, log.get("files", {}), G, pages, ids, field, arch_of)
        rep += more
        print("uploaded files: %s" % dict(state))
    with open(a.work / "report.tsv", "w", encoding="utf-8") as f:
        f.write("\n".join("\t".join(map(str, r)) for r in [["page", "id", "name", "state", "cards on the page", "cards in the file", "left out"]] + rep) + "\n")


if __name__ == "__main__":
    main()
