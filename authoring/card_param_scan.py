#!/usr/bin/env python3
"""Count the parameters that card pages pass to Template:Card, and list the names the template never reads.

    python3 authoring/card_param_scan.py            (from a checkout; reads pages/public-current)

Reads the public snapshot only: no wiki request, no write. The wiki has no Lua, so Template:Card cannot find an unknown
name by itself (its tracking category knows only values without a name and three old names). Run this after a bulk edit
and compare it with "All parameters" on Template:Card/doc.
"""
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "pages" / "public-current"
HIDDEN = {"publication_id", "straight_quotes"}   # never shown, read by our tools
RETIRED = {"version_label", "set_band"}          # never shown, do not write
TOKEN = re.compile(r"<nowiki>.*?</nowiki>|<!--.*?-->|<gallery.*?</gallery>|<ref[^>/]*>.*?</ref>|\{\{|\}\}|\[\[|\]\]|\|", re.S)


def params(text):
    """Top-level parameters of the page's first {{Card}} call, or None. "" holds a value without a name."""
    m = re.search(r"\{\{\s*Card\s*(?=[|\n}])", text)
    if not m:
        return None
    start = m.end(); depth = 1; links = 0; cur = start; parts = []
    for t in TOKEN.finditer(text, start):
        a = t.group()
        if a == "{{":
            depth += 1
        elif a == "}}":
            depth -= 1
            if depth == 0:
                parts.append(text[cur:t.start()]); break
        elif a == "[[":
            links += 1
        elif a == "]]":
            links = max(0, links - 1)
        elif a == "|" and depth == 1 and links == 0:
            parts.append(text[cur:t.start()]); cur = t.end()
    out = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1); out[k.strip()] = v.strip()
        elif p.strip():
            out[""] = p.strip()
    return out


def main():
    rows = [json.loads(x) for x in open(ROOT / "ns-0.jsonl", encoding="utf-8")]
    template = next(json.loads(x) for x in open(ROOT / "ns-10.jsonl", encoding="utf-8") if '"title":"Template:Card"' in x)
    read = lambda r: (ROOT / "payloads" / f"{r['page_id']}.wiki").read_text(encoding="utf-8")
    known = set(re.findall(r"\{\{\{([A-Za-z_0-9]+)", read(template))) | HIDDEN | RETIRED
    count = collections.Counter(); first = collections.defaultdict(list); pages = both = 0
    for r in rows:
        p = params(read(r))
        if p is None:
            continue
        pages += 1; both += bool(p.get("versions") and p.get("printings"))
        for k in p:
            count[k] += 1
            if k not in known and len(first[k]) < 10:
                first[k].append(r["title"])
    print(f"{pages} card pages; versions and printings both set on {both}")
    for k, n in sorted(count.items()):
        print(f"{k or '(no name)'}\t{n}\t{'UNKNOWN ' + '; '.join(first[k]) if k not in known else 'hidden' if k in HIDDEN | RETIRED else ''}")


if __name__ == "__main__":
    main()
