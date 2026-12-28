#!/usr/bin/env python3
"""Fills empty Finish cells in the results tables of the player pages with the place that the event page states. See PLAYER-DECKS.md.

  python3 player_finishes.py --index DATA/index/decks.jsonl.gz --hold-local FILE [--out pages.jsonl]

Reads the wiki and writes nothing to it. --out as in player_decks.py.

Which row belongs to which: by the deck links, not by the names. What counts as a stated place: a number (or a range such as 5–8) in a column
called Finish or Place. The number in a column called "Day 1", "Day 2" and so on counts only when the text above the table says that these are the
standings: on many event pages it only numbers the published list, which has the Top 8 first and everyone else by the alphabet.
A cell that holds anything is never changed; when its number differs from the event page it is named.
"""
import argparse, gzip, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import player_decks as D

VALUE = re.compile(r"(\d+)(st|nd|rd|th)?(?:[–-](\d+)(st|nd|rd|th)?)?$")
SAYS = re.compile(r"in the published standings order|Day \d standings (?:and decks )?in the order|place in the Day \d standings")
NOT = re.compile(r"not the (?:Day \d )?standings")


def plain(cell):
    return re.sub(r"'{2,3}", "", D.REF.sub("", cell)).strip()


def place(cell):
    """The place as written, or None. "4–2" is a record and no place."""
    m = VALUE.match(plain(cell))
    return m.group(0) if m and (not m.group(3) or int(m.group(1)) < int(m.group(3))) else None


def tables(text):
    """[(section, the words above the table, [names of the columns], [rows as cells])]"""
    out, section, words, now = [], "", [], None
    for line in text.split("\n"):
        m = re.match(r"(=+)\s*(.*?)\s*\1\s*$", line)
        if m:
            section, words, now = m.group(2), [], None
        elif line.startswith("{|"):
            now = (section, " ".join(words), [], [])
            out.append(now)
        elif line.startswith("|}"):
            now = None
        elif now is None:
            words.append(D.REF.sub("", line))
        elif line.startswith("!") and not now[3]:
            now[2].extend(plain(h) for h in line[1:].split("!!"))
        elif line.startswith("|") and not line.startswith("|-"):
            c = D.cells(line)
            if c:
                now[3].append(c)
    return out


def stated(events, where):
    """{deck page: (event, place, all decks of that row)}. A deck in two rows of one table, or with two different places, is left out."""
    out, twice = {}, set()
    for event, text in events.items():
        for section, words, names, rows in tables(text):
            at = next((i for i, n in enumerate(names) if n in ("Finish", "Place")), None)
            if at is None and SAYS.search(words) and not NOT.search(words):
                at = next((i for i, n in enumerate(names) if re.match(r"Day \d$", n)), None)
            if at is None:
                continue
            seen = set()
            for c in rows:
                here = {t for cell in c for t in D.links(cell) if where.get(t, ("",))[0] == D.norm(event)}
                twice |= here & seen      # one sheet for two players: it says nothing about who took the place
                seen |= here
                p = place(c[at]) if len(c) > at else None
                if not p:
                    continue
                for t in here:
                    if t in out and out[t][1] != p:
                        twice.add(t)
                    out[t] = (event, p, here)
    return {t: v for t, v in out.items() if t not in twice}


def fill(text, given, where):
    """(new text, [(event, round, written there, on the event page)] that differ)"""
    table, differ = D.Table(text), []
    mine = {}
    for i, row in enumerate(table.rows):
        c = D.cells(row)
        if c and len(c) == 6 and not D.crossed(row, where):
            for t in D.links(c[4] + c[5]):
                if t in given and D.event_of(row) == D.norm(given[t][0]):      # one deck can be linked at two events
                    mine.setdefault((given[t][0], given[t][1], frozenset(given[t][2])), {})[i] = max(D.rank(where[t][1]), D.rank(D.round_of(c[1])))
    for (event, p, _), at in mine.items():
        top = max(at.values())
        i = next(k for k, r in at.items() if r == top)      # one place for several rounds: it belongs to the last one
        c = D.cells(table.rows[i])
        if not c[3] or c[3] in D.EMPTY:
            c[3] = p
            row = table.rows[i]
            table.rows[i] = "| " + " || ".join(c) + row[len(row.rstrip("\n")):]
        else:
            m, v = re.match(r"#?(\d+)(?:st|nd|rd|th)?(?![\d–-])", plain(c[3])), VALUE.match(p)
            if m and not int(v.group(1)) <= int(m.group(1)) <= int(v.group(3) or v.group(1)):
                differ.append((event, D.round_of(c[1]), plain(c[3]), p))
    return table.text(), differ


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True, type=Path); ap.add_argument("--hold-local", required=True, type=Path); ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    import gemp_files as F
    held = F.holds(a.hold_local)
    decks = [json.loads(l) for l in gzip.open(a.index, "rt", encoding="utf-8")]
    decks = [d for d in decks if not held(str(d["id"]), d["page"])]
    where = D.places(decks)
    now, _ = D.read(F.api, sorted({p["page"] for d in decks for p in d["players"] if p.get("page")}))
    events, _ = D.read(F.api, sorted({d["event"]["page"] for d in decks if (d.get("event") or {}).get("page")}))
    given, new = stated({e: t for e, (t, _) in events.items()}, where), {}
    for n, (text, _) in now.items():
        if held("", n):
            continue
        try:
            filled, differ = fill(text, given, where)
        except ValueError:
            continue
        for event, name, there, here in differ:
            print("  differs: %s | %s (%s) | %s on the player page, %s on the event page" % (n, event, name, there, here))
        if filled != text:
            new[n] = filled
    print("%d pages have a Finish cell to fill" % len(new))
    if a.out:
        a.out.write_text("".join(json.dumps({"title": n, "text": t, "base": now[n][1]}, ensure_ascii=False) + "\n" for n, t in new.items()), encoding="utf-8")


if __name__ == "__main__":
    main()
