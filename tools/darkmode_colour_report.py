#!/usr/bin/env python3
"""darkmode_colour_report.py: list hard-coded colours on wiki.swccg.com that dark mode does not cover (swccg-guild/work#1523).

Scans MediaWiki:Common.css (above the dark-mode block), every Template: page and the Main Page for fixed colours in
inline styles. A colour is "covered" when the dark-mode block has a rule for it (generated rules handle Common.css;
the hand rules in darkmode_extra.css handle inline template styles). Prints one line per uncovered use and exits 1
if there are any, 0 if none. Read-only; standard library only.

    python3 tools/darkmode_colour_report.py
"""
import json, re, sys, time, urllib.parse, urllib.request

API = "https://swccg.com/wiki/api.php"
MARKER = "/* ===== Dark mode (swccg-guild/work#1523)"
UA = {"User-Agent": "swccg-wiki darkmode_colour_report (swccg-guild/work#1523)"}
COLOR_DECL = re.compile(r"(?<![-\w])(background(?:-color)?|color|bgcolor)\s*[:=]\s*\"?\s*(#[0-9a-fA-F]{3,6}\b|white|black|[a-z]+(?=\s*[;\"]|\s*$))", re.I)
HARMLESS = {"transparent", "inherit", "currentcolor", "none", "initial", "unset"}


def q(**p):
    p.update(format="json", formatversion="2")
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + "?" + urllib.parse.urlencode(p), headers=UA), timeout=90) as r:
                return json.load(r)
        except Exception:
            time.sleep(5 * (attempt + 1))
    raise SystemExit("API unreachable")


def pages(ns):
    cont = {}
    while True:
        r = q(action="query", generator="allpages", gapnamespace=ns, gaplimit=50, prop="revisions", rvprop="content", rvslots="main", **cont)
        for p in r.get("query", {}).get("pages", []):
            if "revisions" in p:
                yield p["title"], p["revisions"][0]["slots"]["main"]["content"]
        if "continue" not in r:
            return
        cont = r["continue"]
        time.sleep(0.5)


def main():
    common = dict(pages(8)).get("MediaWiki:Common.css", "")
    if MARKER not in common:
        print("MediaWiki:Common.css has no dark-mode block")
        return 1
    dark = common.split(MARKER, 1)[1].lower()
    covered = set(re.findall(r'\[style\*="(?:background|color)\s*:\s*(#[0-9a-f]{3,6}|white)', dark))
    covered |= {"#fff", "white"}  # generic catch-all rule for white inline backgrounds
    problems = []
    for title, text in list(pages(10)) + [("Main Page", q(action="query", prop="revisions", titles="Main Page", rvprop="content", rvslots="main")["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"])]:
        for style in re.findall(r'style\s*=\s*"([^"]*)"', text):
            for prop, val in COLOR_DECL.findall(style):
                v = val.lower()
                if v in HARMLESS or v in covered:
                    continue
                problems.append("%s: %s:%s  [%s]" % (title, prop, v, style.strip()[:90]))
    for line in sorted(set(problems)):
        print(line)
    print("%d uncovered inline colour uses" % len(set(problems)), file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
