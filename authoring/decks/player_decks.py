#!/usr/bin/env python3
"""Puts the decks of an event that are missing from their player's page into the results table there. See PLAYER-DECKS.md.

  python3 player_decks.py --index DATA/index/decks.jsonl.gz --hold-local FILE [--list missing.tsv] [--out pages.jsonl]

Reads the wiki and writes nothing to it: it prints what is missing. --list gets the missing decks, one a line. --out gets the new text of the
pages, one JSON object a line, {"title", "text", "base": the revision the text replaces}. --hold-local is the hold list of gemp_files.py.

Only adds: a link into an empty Dark or Light cell of the row for the same event and round, or a new row in the order of the dates.
Whatever does not fit the usual table is left alone and named, for somebody to do by hand.
The date, the round and the format are written as on the pages of the other players of the event, so nothing is made up here.
"""
import argparse, collections, gzip, json, os, re, sys
from pathlib import Path

HEAD = "! Date !! Event !! Format !! Finish !! Dark !! Light"
SPLIT = re.compile(r"(?m)^\|-[ \t]*\n")
LINK = re.compile(r"\[\[\s*:?([^\]|#\n]+)[^\]\n]*\]\]")
REF = re.compile(r"<ref[^>/]*/>|<ref.*?</ref>", re.S)
EMPTY = ("", "—", "–", "-")
MONTHS = "January February March April May June July August September October November December".split()


def norm(t):
    t = re.sub(r"\s+", " ", t.replace("_", " ").replace("&#39;", "'")).strip()
    return t[:1].upper() + t[1:]


def links(text):
    return {norm(m) for m in LINK.findall(text)}


def cells(row):
    """The cells of a row that is written on one line, or None. "||" inside a link or a note does not split."""
    row = row.rstrip("\n")
    if not row.startswith("|") or "\n" in row:
        return None
    hidden = []
    hide = lambda m: hidden.append(m.group(0)) or "\0%d\0" % (len(hidden) - 1)
    plain = re.sub(r"<ref[^>/]*/>|<ref.*?</ref>|\[\[.*?\]\]|\{\{.*?\}\}", hide, row[1:])
    def back(s):
        while "\0" in s:
            s = re.sub(r"\0(\d+)\0", lambda m: hidden[int(m.group(1))], s)
        return s.strip()
    return [back(c) for c in plain.split("||")]


def round_of(cell):
    """'[[Event]] (Day 1)<ref../>' -> 'Day 1'"""
    m = re.match(r"\s*\(([^()]*)\)", REF.sub("", cell).split("]]", 1)[-1])
    return m.group(1).strip() if m else ""


def rank(name):
    s = (name or "").lower()
    for k, r in (("final four", 11), ("quarterfinal", 10), ("semifinal", 11), ("final confrontation", 13), ("finals", 13), ("final", 13)):
        if k in s:
            return r
    m = re.search(r"top (\d+)", s)
    if m:
        return 12 - int(m.group(1)) / 8 if int(m.group(1)) <= 16 else 8
    m = re.search(r"day (\d)", s)
    return int(m.group(1)) if m else 0


def when(text):
    """(year, month, day) of a date as the pages write it, or None"""
    y = re.findall(r"\b((?:19|20)\d\d)\b", text)
    if not y:
        return None
    m = re.search("|".join(MONTHS), text)
    d = re.search(r"\b(\d{1,2})\b(?!\d)", text.split(m.group(0))[0]) if m else None
    return int(y[0]), MONTHS.index(m.group(0)) + 1 if m else 0, int(d.group(1)) if d else 0


class Table:
    def __init__(self, text):
        """The one results table with the usual heading"""
        at = [m.start() for m in re.finditer(re.escape(HEAD) + r"[ \t]*\n", text)]
        if len(at) != 1:
            raise ValueError("%d results tables with the usual heading" % len(at))
        start = at[0] + len(HEAD)
        start = text.index("\n", start) + 1
        end = text.find("\n|}", start - 1)
        if end < 0 or "{|" in text[start:end + 1]:
            raise ValueError("the end of the results table is not clear")
        self.before, self.body, self.after = text[:start], text[start:end + 1], text[end + 1:]
        self.rows = [r for r in SPLIT.split(self.body)]
        self.marks = SPLIT.findall(self.body)

    def text(self):
        out = self.rows[0]
        for mark, row in zip(self.marks, self.rows[1:]):
            out += mark + row
        return self.before + out + self.after


def event_of(row):
    c = cells(row)
    if not c or len(c) < 2:
        return None
    found = LINK.findall(c[1])
    return norm(found[0]) if found else None


def stage_of(deck):
    """The round of a deck: from the index, or from the title of the page when the page has no Stage line"""
    if deck.get("stage"):
        return deck["stage"]
    m = re.match(r"(?:19|20)\d\d .*?\b(Top \d+|Day \d|Quarterfinals|Semifinals|Finals)\b.* (?:DS|LS)\b", deck["page"])
    return m.group(1) if m else ""


def places(decks):
    """{deck page: (event page, round, side)}"""
    return {norm(d["page"]): (norm(d["event"]["page"]), stage_of(d), d["side"]) for d in decks if (d.get("event") or {}).get("page")}


def crossed(row, where):
    """Whether a deck stands in the column of the other side"""
    c = cells(row)
    return any(where.get(t, ("", "", side))[2] not in (side, None) for at, side in ((4, "Dark"), (5, "Light")) if len(c) == 6 for t in links(c[at]))


def usual(pages, decks):
    """How the pages write each (event, stage): {(event, stage): {"date","round","format"}}, and {event: {"date","format"}}"""
    where = places(decks)
    seen = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for text in pages.values():
        try:
            table = Table(text)
        except ValueError:
            continue
        for row in table.rows:
            c = cells(row)
            if not c or len(c) != 6:
                continue
            event = event_of(row)
            stages = {where[t][1] for t in links(c[4] + c[5]) if t in where and where[t][0] == event}
            date, form = REF.sub("", c[0]).strip().strip("'"), REF.sub("", c[2]).strip()
            for key in [event] + [(event, s) for s in stages if len(stages) == 1]:
                if when(date):
                    seen[key]["date"][date] += 1
                if form:
                    seen[key]["format"][form] += 1
                if len(stages) == 1:
                    seen[key]["round"][round_of(c[1])] += 1
    return {k: {f: n.most_common(1)[0][0] for f, n in v.items()} for k, v in seen.items()}


def add(text, missing, use, where, labels):
    """(new text, [(deck, why it was left)]). missing: decks of this player from the index; labels: {deck page: words for the link}"""
    table, left = Table(text), []
    groups = collections.OrderedDict()
    for d in missing:
        groups.setdefault((norm(d["event"]["page"]), stage_of(d)), []).append(d)
    link = lambda d: "[[%s|%s]]" % (d["page"], labels.get(norm(d["page"])) or d["strategy"])
    for (event, stage), decks in sorted(groups.items(), key=lambda g: (g[1][0]["date"] or "", rank(g[0][1]), g[0][1])):
        how = {**use.get(event, {}), **use.get((event, stage), {})}
        if not how.get("date") or not how.get("format"):
            left += [(d, "no other page says how to write the date and the format") for d in decks]
            continue
        name = how.get("round", stage) if (event, stage) in use else stage
        same = [i for i, r in enumerate(table.rows) if event_of(r) == event]
        if stage and not name and (same or any(e == event and s != stage for e, s in groups)):
            name = stage
        held = {i: {where[t][1] for t in links(table.rows[i]) if where.get(t, ("", "", ""))[0] == event} for i in same}
        fits = [i for i in same if held[i] == {stage}]
        blank = [i for i in same if not held[i] and round_of(cells(table.rows[i])[1]) == name]
        odd = [i for i in same if len(cells(table.rows[i])) != 6 or crossed(table.rows[i], where)]
        if odd or len(fits) > 1 or (not fits and len(blank) > 1):
            left += [(d, "the rows of the event are not as usual") for d in decks]
            continue
        dark = [d for d in decks if d["side"] == "Dark"]
        light = [d for d in decks if d["side"] == "Light"]
        for d in decks:
            if d["side"] not in ("Dark", "Light"):
                left.append((d, "no side"))
        if fits or blank:
            i = (fits or blank)[0]
            row = table.rows[i]
            c = cells(row)
            for at, part in ((4, dark), (5, light)):
                if part:
                    old = [] if c[at] in EMPTY else [c[at]]
                    c[at] = "<br>".join(old + [link(d) for d in part])
            table.rows[i] = "| " + " || ".join(c) + "\n"
            continue
        # a row without a round next to a new one: say which round it is
        if same:
            for i in same:
                c = cells(table.rows[i])
                if not round_of(c[1]) and len(held[i]) == 1 and list(held[i])[0]:
                    c[1] = c[1].replace("]]", "]] (%s)" % list(held[i])[0], 1)
                    table.rows[i] = "| " + " || ".join(c) + "\n"
        new = "| %s || [[%s]]%s || %s ||  || %s || %s\n" % (how["date"], event, " (%s)" % name if name else "", how["format"],
                                                             "<br>".join(map(link, dark)) or "—", "; ".join(map(link, light)) or "—")
        table_insert(table, new, when(how["date"]), event, rank(name or stage), use, where)
    return table.text(), left


def table_insert(table, new, date, event, place, use, where):
    """Newest first, as the pages have it; within an event the later round first."""
    known = []
    for i, row in enumerate(table.rows):
        c = cells(row)
        if not c or len(c) < 2:
            continue
        e = event_of(row)
        known.append((i, when(REF.sub("", c[0])) or when(use.get(e, {}).get("date", "")), e,
                      rank(round_of(c[1])) or max([rank(where[t][1]) for t in links(row) if t in where and where[t][0] == e] or [0])))
    at = None
    same = [k for k in known if k[2] == event]
    if same:
        at = next((i for i, _, _, r in same if r < place), same[-1][0] + 1)
    else:
        at = next((i for i, d, _, _ in known if d and d < date), known[-1][0] + 1 if known else len(table.rows))
    if at == len(table.rows) and table.rows and not table.rows[-1].endswith("\n"):
        table.rows[-1] += "\n"
    if table.rows == [""]:
        table.rows = [new]
        return
    table.rows.insert(at, new)
    table.marks.insert(min(at, len(table.marks)) if at else 0, "|-\n")


def labels_of(texts, wanted):
    """{deck page: the words the event page has for it}"""
    seen = collections.defaultdict(collections.Counter)
    for text in texts:
        for page, words in re.findall(r"\[\[([^\]|\n]+)\|([^\]\n]+)\]\]", text):
            if norm(page) in wanted and words.strip() not in EMPTY:
                seen[norm(page)][words.strip()] += 1
    return {k: c.most_common(1)[0][0] for k, c in seen.items()}


def absent(pages, decks, moved, held=lambda title: False):
    """{player page: [decks that the page does not link]}. held(title): whether a page stays as it is"""
    have, out = {n: links(t) for n, t in pages.items()}, collections.OrderedDict()
    for d in decks:
        for p in d["players"]:
            n = p.get("page") and norm(moved.get(p["page"], p["page"]))
            if n in have and not held(n) and norm(d["page"]) not in have[n]:
                out.setdefault(n, []).append(d)
    return out


def read(api, titles):
    """({title: (text, revision)}, {name asked for: name of the page it leads to})"""
    out, moved = {}, {}
    for k in range(0, len(titles), 50):
        q = api(action="query", titles="|".join(titles[k:k + 50]), redirects=1, prop="revisions", rvprop="content|ids", rvslots="main")["query"]
        step = {m["from"]: m["to"] for m in q.get("normalized", []) + q.get("redirects", [])}
        for a in titles[k:k + 50]:
            b = a
            for _ in range(3):
                b = step.get(b, b)
            if b != a:
                moved[a] = b
        for p in q["pages"]:
            if p.get("revisions"):
                out[norm(p["title"])] = (p["revisions"][0]["slots"]["main"]["content"], p["revisions"][0]["revid"])
    return out, moved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True, type=Path); ap.add_argument("--hold-local", required=True, type=Path)
    ap.add_argument("--list", type=Path); ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import gemp_files as F
    held = F.holds(a.hold_local)      # stops when the list is not there
    decks = [json.loads(l) for l in gzip.open(a.index, "rt", encoding="utf-8")]
    decks = [d for d in decks if not held(str(d["id"]), d["page"])]
    now, moved = read(F.api, sorted({p["page"] for d in decks for p in d["players"] if p.get("page")}))
    pages = {n: t for n, (t, _) in now.items()}
    todo = absent(pages, decks, moved, lambda title: held("", title))
    event = lambda d: (d.get("event") or {}).get("page")
    events, _ = read(F.api, sorted({event(d) for ds in todo.values() for d in ds if event(d)}))
    labels = labels_of([t for t, _ in events.values()], {norm(d["page"]) for ds in todo.values() for d in ds})
    use, where, new, left = usual(pages, decks), places(decks), {}, []
    for n, ds in todo.items():
        left += [(n, d, "no event") for d in ds if not event(d)]
        ds = [d for d in ds if event(d)]
        try:
            text, over = add(pages[n], ds, use, where, labels) if ds else (pages[n], [])
        except ValueError as e:
            text, over = pages[n], [(d, str(e)) for d in ds]
        left += [(n, d, why) for d, why in over]
        if text != pages[n]:
            new[n] = text
    print("%d decks of %d players are missing; %d pages can be filled, %d decks are for somebody to do by hand" % (
        sum(map(len, todo.values())), len(todo), len(new), len(left)))
    for n, d, why in left:
        print("  by hand: %s | %s | %s" % (n, d["page"], why))
    if a.list:
        tmp = a.list.with_suffix(".tmp")
        tmp.write_text("".join("%s\t%s\n" % (n, d["page"]) for n, ds in todo.items() for d in ds), encoding="utf-8")
        os.replace(tmp, a.list)
    if a.out:
        a.out.write_text("".join(json.dumps({"title": n, "text": t, "base": now[n][1]}, ensure_ascii=False) + "\n" for n, t in new.items()), encoding="utf-8")


if __name__ == "__main__":
    main()
