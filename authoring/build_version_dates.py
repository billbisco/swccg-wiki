#!/usr/bin/env python3
"""Build version-dates.json and event-dates-all.json for version_after_event.py (swccg-guild/work#1544). Read-only API.

  python3 build_version_dates.py [workdir] [--allow-lost]

Reads every card page (pages with {{Card), all Template:Card errata/* tables, the set pages and the event pages named by Category:Decklists pages, then writes both JSON files next to this
script. A rebuild that would drop rows whose pages still exist stops without saving (guard_rows; --allow-lost overrides).
Dumps are cached in workdir (default ./vd-work) so a rerun only refetches what is missing (delete to refresh).
Date of a version page, in order: |released=, its column date in Template:Card errata/<family>, the first date on its own
"(this page)" line of the errata history, the set's release date (first printings only), the year in its title.
"""
from __future__ import annotations

import collections
import gzip
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import version_after_event as V  # noqa: E402

API = "https://swccg.com/wiki/api.php"
FIELDS = ["title", "side", "type", "set", "versions", "released"]


def q(**k):
    k.setdefault("format", "json")
    k.setdefault("formatversion", 2)
    for i in range(8):
        try:
            req = urllib.request.Request(API, data=urllib.parse.urlencode(k).encode(),
                                         headers={"User-Agent": "swccg-wiki-maint/1.0"})
            return json.load(urllib.request.urlopen(req, timeout=90))
        except Exception as e:  # noqa: BLE001
            print("retry", e, file=sys.stderr)
            time.sleep(8)
    raise RuntimeError("API failed")


def gen(**k):
    cont = {}
    while True:
        d = q(**k, **cont)
        yield from d.get("query", {}).get("pages", [])
        if "continue" not in d:
            return
        cont = d["continue"]
        time.sleep(0.2)


def texts(titles):
    out = {}
    titles = list(dict.fromkeys(titles))
    for i in range(0, len(titles), 50):
        d = q(action="query", prop="revisions", rvprop="content", rvslots="main", titles="|".join(titles[i:i + 50]),
              redirects=1)["query"]
        red = {x["from"]: x["to"] for x in d.get("normalized", []) + d.get("redirects", [])}
        got = {p["title"]: p["revisions"][0]["slots"]["main"]["content"] for p in d["pages"] if "revisions" in p}
        for t in titles[i:i + 50]:
            f = red.get(t, t)
            out[t] = got.get(red.get(f, f))
        time.sleep(0.2)
    return out


def is_set_page(t) -> bool:
    return bool(t) and ("expansion-infobox" in t or "{{Set infobox" in t)


def cached(path: Path, make):
    if path.exists():
        return json.load(gzip.open(path, "rt"))
    d = make()
    json.dump(d, gzip.open(path, "wt"))
    return d


def card_dump():
    out = []
    for p in gen(action="query", generator="allpages", gapnamespace=0, gapfilterredir="nonredirects", gaplimit=50,
                 prop="revisions", rvprop="content", rvslots="main"):
        t = p.get("revisions", [{}])[0].get("slots", {}).get("main", {}).get("content", "")
        if "{{Card\n" not in t and "{{Card|" not in t:
            continue
        d = {"page": p["title"]}
        for m in re.finditer(r"^\|(\w+)=(.*?)(?=^\|\w+=|^\}\})", t, re.M | re.S):
            if m.group(1) in FIELDS:
                d[m.group(1)] = re.sub(r"<ref[^>]*?/>|<ref[^>]*>.*?</ref>", "", m.group(2), flags=re.S).strip()[:400]
        m = re.search(r"^\* '''[^']+''' \(this page\)[^\n]*", t, re.M)
        d["this_line"] = m.group(0)[:600] if m else None
        out.append(d)
    return out


def by_floor(hi, *floors, weak=None):
    """First day a version dated "by hi" can be from. A floor later than hi says nothing about it (the first exact date
    in Virtual Block 4 is 7 December 2009, its slips are known by 3 October): it is left out, never cut down to hi.
    weak (weak_floor) is used when no floor is left, so that the row keeps a limit; without it the check could not tell
    a card of a much later set from one that may be older than the event."""
    return max((x for x in floors if x and x <= hi), default=None) or (weak if weak and weak <= hi else "0000-00-00")


def set_floor(date, known):
    """A set's date as the lower limit of its "by" cards, or None when a card of the set was known before that date."""
    return None if date and known and known < date else date


def weak_floor(line, earliest):
    """1 January of the year before the first day any card of a Virtual set is recorded for ("on" or "by"). Not for
    Decipher printings (line D): their "by" is often only the day an old card's picture was archived."""
    return f"{int(earliest[:4]) - 1}-01-01" if line != "D" and earliest else None


def lost_rows(old, new, exists):
    """Pages of the old table that the new one lacks although exists(titles) still finds them. A deleted, renamed or
    redirected page may go."""
    gone = sorted(set(old) - set(new))
    return sorted(set(exists(gone))) if gone else []


def live_card_pages(titles):
    """Those of the titles that are still card pages on the wiki (not missing, not redirects)."""
    out = []
    for i in range(0, len(titles), 50):
        for p in q(action="query", prop="revisions|info", rvprop="content", rvslots="main",
                   titles="|".join(titles[i:i + 50]))["query"]["pages"]:
            if p.get("missing") or p.get("redirect"):
                continue
            if re.search(r"\{\{Card\s*[|\n]", p["revisions"][0]["slots"]["main"]["content"]):
                out.append(p["title"])
        time.sleep(0.2)
    return out


def guard_rows(path: Path, new, exists=live_card_pages):
    """Stop (SystemExit) when saving `new` over `path` would lose rows of pages that still exist."""
    if not path.exists():
        return
    lost = lost_rows(json.loads(path.read_text("utf-8")), new, exists)
    if lost:
        sys.exit(f"not saved: {path.name} would lose {len(lost)} rows whose pages still exist, for example "
                 + "; ".join(lost[:5]) + ". Old or partial dumps in the workdir? Delete them and run again.")


def save(path: Path, text: str):
    """Write next to the file, then swap it in, so that a reader never sees half a table."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, "utf-8")
    tmp.replace(path)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    allow_lost = "--allow-lost" in args
    args = [a for a in args if a != "--allow-lost"]
    wd = Path((args or ["vd-work"])[0])
    wd.mkdir(exist_ok=True)
    cards = cached(wd / "cards.json.gz", card_dump)
    errata = cached(wd / "errata.json.gz", lambda: {p["title"]: p["revisions"][0]["slots"]["main"]["content"] for p in gen(
        action="query", generator="allpages", gapprefix="Card errata/", gapnamespace=10, gaplimit=50, prop="revisions",
        rvprop="content", rvslots="main")})
    names = sorted({c.get("set") for c in cards if c.get("set")})
    # a set whose name is also a card title has its page at "X (expansion)" or "X (set)" (Death Star II, Coruscant)
    sets = cached(wd / "sets2.json.gz", lambda: texts([n + q for n in names for q in ("", " (expansion)", " (set)")]))
    sets = {n: next((t for t in (sets.get(n + q) for q in ("", " (expansion)", " (set)")) if is_set_page(t)), sets.get(n))
            for n in names}
    decks = cached(wd / "deck-events.json.gz", lambda: sorted({e for p in gen(
        action="query", generator="categorymembers", gcmtitle="Category:Decklists", gcmlimit=50, gcmnamespace=0,
        prop="revisions", rvprop="content", rvslots="main")
        if (e := V.deck_event(p["revisions"][0]["slots"]["main"]["content"]))}))
    events = cached(wd / "events.json.gz", lambda: texts(decks))

    cols = {}
    for txt in errata.values():
        for m in re.finditer(r"\{\{Errata col\|page=([^|}]+)", txt):
            seg = txt[m.end():m.end() + 3000]
            seg = seg[:seg.find("{{Errata col|")] if "{{Errata col|" in seg else seg
            dm = re.search(r"\|date=([^|}]*)", seg)
            if dm and dm.group(1).strip():
                cols.setdefault(m.group(1).strip(), dm.group(1).strip())
    setdate, setpre = {}, {}
    for s, t in sets.items():
        if V.set_prerelease(t):
            setpre[s] = V.set_prerelease(t)
        m = re.search(r"^! (?:Date|Released|Release date)s?\s*\n\|\s*([^\n]*)", t or "", re.M)
        if m and V.interval(m.group(1)):
            setdate[s] = V.interval(m.group(1))

    def qual(c):
        t = c.get("title") or "\0"
        return c["page"][len(t):] if c["page"].startswith(t) else c["page"]

    first = collections.defaultdict(list)
    sure = {}      # last day the earliest written date of a card of the set allows ("May 2005" -> 31 May): out by then
    for c in cards:
        rel = c.get("released", "")
        if V.interval(rel) and not V.LATE_RX.search(qual(c)) and not V.is_by(rel):
            first[c.get("set")].append(V.interval(rel)[0])
            sure[c.get("set")] = min(V.interval(rel)[1], sure.get(c.get("set"), "9999"))
    known = {}     # earliest day by which a card of the set is known to exist ("by D"): the set is no younger than that
    for c in cards:
        rel = c.get("released", "")
        if V.interval(rel) and V.is_by(rel) and not V.LATE_RX.search(qual(c)):
            known[c.get("set")] = min(V.interval(rel)[1], known.get(c.get("set"), "9999"))

    def prose(c):
        line = c.get("this_line")
        if not line:
            return None
        line = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?(</ref>|$)", "", line)[:200]
        m = re.search(r"(by )?((?:\d{1,2} )?(?:" + "|".join(V.MONTHS) + r") (\d{4}))", line)
        if not m or "previous" in line[:m.start()]:
            return None
        ty = V.title_year(c["page"])
        return None if ty and ty != m.group(3) else (m.group(1) or "") + m.group(2)

    rows, src = {}, collections.Counter()
    for c in cards:
        p = c["page"]
        fam = re.sub(r"^\{\{Card versions/|\}\}$", "", c.get("versions") or "") or p
        late = bool(V.LATE_RX.search(qual(c)))
        sdate = None
        if not late:
            sdate = setdate.get(c.get("set")) or ((min(first[c["set"]]),) * 2 if first.get(c.get("set")) else None)
        s = next(((how, val) for how, val in (("released", c.get("released")), ("errata column", cols.get(p)),
                                               ("errata history line", prose(c))) if val and V.interval(val)), None)
        by = False
        if s:
            lo, hi = V.interval(s[1])
            by = V.is_by(s[1])
        elif sdate:
            s, (lo, hi) = ("set date", sdate[0]), sdate
        elif V.title_year(p):
            y = V.title_year(p)
            s, lo, hi = ("title year", y), y + "-01-01", y + "-12-31"
        else:
            s, lo, hi = ("undated", ""), None, None
        if by:   # known by hi, maybe earlier: no older than the title year or (a first printing) the set's release
            # no younger than the set's own first surely dated card (Virtual Set 10: 17 July 2005, set page: 29 August)
            exact = min(first[c["set"]]) if first.get(c.get("set")) else None
            sfloor = set_floor(min(x for x in (sdate[0], sure.get(c.get("set"))) if x) if sdate else None,
                               known.get(c.get("set")))
            seen = [x for x in (exact, known.get(c.get("set")),
                                sdate[0] if sdate else None) if x]
            lo = by_floor(hi, (V.title_year(p) + "-01-01") if V.title_year(p) else None, sfloor,
                          weak=weak_floor(V.line(c.get("set") or ""), min(seen) if seen else None))
        rows[p] = [c.get("title"), c.get("side"), c.get("type"), fam, lo, hi, by,
                   (s[0] + ": " + V._clean(s[1])[:70]).strip(": "), V.line(c.get("set") or ""), late,
                   None if late else setpre.get(c.get("set"))]
        src[s[0]] += 1
    if not allow_lost:
        guard_rows(HERE / "version-dates.json", rows)
    save(HERE / "version-dates.json", json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
    ev = {}
    for e, t in events.items():
        m = re.search(r"^! Dates?\s*\n\|\s*([^\n]*)", t or "", re.M)
        y = re.match(r".*?(\d{4})", e)
        iv = V.interval(m.group(1) if m else "", y.group(1) if y else "")
        if iv:
            ev[e] = list(iv)
    save(HERE / "event-dates-all.json", json.dumps(ev, indent=0, sort_keys=True))
    print(dict(src), "events", len(ev))


if __name__ == "__main__":
    main()
