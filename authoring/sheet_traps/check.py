"""python3 check.py --cards cards.json --pages pages.json [--readings readings.json] [--alias alias.json]
                    [--retitled retitled.json] [--dates dates.json] [--rule COMBO ...]          prints a TSV, one flag per line (no network)"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import traps  # noqa: E402


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    for x in ("cards", "pages"):
        a.add_argument("--" + x, required=True)
    for x in ("readings", "alias", "retitled", "dates"):
        a.add_argument("--" + x)
    a.add_argument("--rule", nargs="*")
    a = a.parse_args(argv)
    load = lambda p: json.load(open(p, encoding="utf-8")) if p else {}  # noqa: E731
    cards, pages = traps.Cards(load(a.cards)), load(a.pages)
    readings, alias, dates = load(a.readings), load(a.alias), load(a.dates)
    retitled, n = load(a.retitled), collections.Counter()
    for t in sorted(pages):
        for f in traps.check(t, readings.get(t) or [], pages[t], cards, dates.get(t, ""), alias, "", retitled):
            if not a.rule or f[0] in a.rule:
                n[f[0]] += 1
                print("\t".join((t,) + f))
    missing = [t for t in readings if t not in pages]
    print(len(pages), "pages,", dict(n), "| readings without a page:", len(missing), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
