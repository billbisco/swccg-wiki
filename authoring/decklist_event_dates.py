"""Event date of every decklist page (all eras), for decklist_lint --event-dates (swccg-guild/work#1544).

  python3 decklist_event_dates.py [out.json]     (default decklist_v3/event_dates.json)

Each Category:Decklists page -> its event ('''Event:''' line, else the first [[link]] after "at" / "in" in the intro)
-> the event page's Dates row (infobox "! Dates", or a '''Dates:''' line). Umbrella events (e.g. "2022 Regional
Championships") give each stage its own date from the event page's results table (row "Yavin 4 Regionals || 10
September 2022 ||"), matched by the deck's '''Stage:''' line or its title. The value is the event's first day (ISO; a
month or a year when the page gives no more). Decks are registered at the start, so the first day decides which
version of a card was in force. Output: {page: start date}.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://swccg.com/wiki/api.php"
MON = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November "
                                       "December".split())}
MON.update({k[:3]: v for k, v in list(MON.items())})


def parse_range(s: str | None):
    """'21–24 August 2014' -> ('2014-08-21', '2014-08-24'); '30 May – 1 June 2015'; 'December 2, 2017'; '2014'."""
    if not s:
        return None
    s = re.sub(r"<ref.*", "", s)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s).replace("&ndash;", "–").replace("&nbsp;", " ")
    s = re.sub(r"\([^)]*\)", "", s)
    seq = []
    for t in re.findall(r"\d{4}|\d{1,2}(?:st|nd|rd|th)?|[A-Z][a-z]+", s):
        if re.fullmatch(r"\d{4}", t):
            seq.append(("y", int(t)))
        elif t[0].isdigit():
            seq.append(("d", int(re.match(r"\d+", t).group())))
        elif t in MON:
            seq.append(("m", MON[t]))
    if not any(k == "y" for k, _ in seq):
        return None
    pts, cur = [], {}
    for k, v in seq:
        if k in cur:
            pts.append(cur)
            cur = {}
        cur[k] = v
        if k == "y":
            pts.append(cur)
            cur = {}
    if cur:
        pts.append(cur)
    y = m = None
    for p in reversed(pts):
        if "y" in p:
            y = p["y"]
        else:
            p["y"] = y
        if "m" in p:
            m = p["m"]
        elif "d" in p:
            p["m"] = m
    pts = [p for p in pts if p.get("y")]
    if not pts:
        return None

    def iso(p):
        if p.get("m") is None:
            return f"{p['y']}"
        if p.get("d") is None:
            return f"{p['y']}-{p['m']:02d}"
        return f"{p['y']}-{p['m']:02d}-{p['d']:02d}"
    return iso(pts[0]), iso(pts[-1])


def event_dates(text: str):
    m = (re.search(r"!\s*Dates?\s*\n\|\s*([^\n]*)", text) or re.search(r"'''Dates?:'''\s*([^\n]*)", text)
         or re.search(r"^\|\s*dates?\s*=\s*([^\n]*)", text, re.M))
    return parse_range(m.group(1)) if m else None


def stage_table(text: str) -> dict:
    out = {}
    for m in re.finditer(r"^\|\s*(.+?)\s*\|\|\s*([^|\n]*\d{4}[^|\n]*?)\s*\|\|", text, re.M):
        name = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", m.group(1)).strip()
        r = parse_range(m.group(2))
        if r and len(name) < 60:
            out[name.lower()] = r
    return out


def deck_event(title: str, text: str):
    m = re.search(r"'''Event:'''\s*\[\[([^\]|]+)", text)
    if not m:
        m = re.search(r" (?:at|in) (?:the )?\[\[([^\]|]+)", text.split("\n==")[0])
    st = re.search(r"'''Stage:'''\s*([^\n]*)", text)
    return (m.group(1).strip() if m else None), (st.group(1).strip() if st else None)


def date_for(title: str, stage: str | None, ev: dict):
    """ev: {'d': (start, end) or None, 'st': stage table}. -> ((start, end), how) or (None, None)"""
    if ev["st"]:
        cands = []
        if stage:
            cands += [stage.lower(), (stage + " Regionals").lower()]
        m = re.match(r"\d{4} (.+? (?:Regionals|Regional|Championship|Nationals|States|Open))\b", title)
        if m:
            cands.append(m.group(1).lower())
        for c in cands:
            if c in ev["st"]:
                return ev["st"][c], "stage"
    return (ev["d"], "event") if ev["d"] else (None, None)


def _q(**p):
    p.update(format="json", formatversion=2)
    for k in range(6):
        try:
            req = urllib.request.Request(API, data=urllib.parse.urlencode(p).encode(),
                                         headers={"User-Agent": "swccg-wiki-lint/1.0"})
            return json.load(urllib.request.urlopen(req, timeout=120))
        except Exception:  # noqa: BLE001
            time.sleep(4 * (k + 1))
    raise RuntimeError("API unreachable")


def _contents(titles):
    titles = list(titles)
    for i in range(0, len(titles), 50):
        b = titles[i:i + 50]
        d = _q(action="query", prop="revisions", rvprop="content", rvslots="main", titles="|".join(b), redirects=1)
        qq = d["query"]
        nm = {x["from"]: x["to"] for x in qq.get("normalized", [])}
        rd = {x["from"]: x["to"] for x in qq.get("redirects", [])}
        pages = {p["title"]: p for p in qq["pages"]}
        for t in b:
            p = pages.get(rd.get(nm.get(t, t), nm.get(t, t)), {})
            r = p.get("revisions")
            yield t, (r[0]["slots"]["main"]["content"] if r else "")
        time.sleep(0.2)


def build() -> dict:
    titles, cont = [], {}
    while True:
        d = _q(action="query", list="categorymembers", cmtitle="Category:Decklists", cmlimit="max", cmnamespace=0, **cont)
        titles += [x["title"] for x in d["query"]["categorymembers"]]
        if "continue" not in d:
            break
        cont = d["continue"]
    decks = {t: deck_event(t, tx) for t, tx in _contents(titles)}
    evs = {e: {"d": event_dates(tx), "st": stage_table(tx)} for e, tx in
           _contents(sorted({e for e, _ in decks.values() if e}))}
    out = {}
    for t, (e, st) in sorted(decks.items()):
        if not e:
            continue
        r, how = date_for(t, st, evs[e])
        if r:
            out[t] = r[0]
    return out


def load(path: str | Path | None = None) -> dict:
    """{page: start date} from the shipped event_dates.json (or path)."""
    p = Path(path) if path else Path(__file__).resolve().parent / "decklist_v3" / "event_dates.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: (v["date"] if isinstance(v, dict) else v) for k, v in d.items()}


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "decklist_v3" / "event_dates.json"
    res = build()
    out.write_text(json.dumps(res, ensure_ascii=False, indent=0, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    print(len(res), "decklists dated ->", out)
