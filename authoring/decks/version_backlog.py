#!/usr/bin/env python3
"""Which card versions that decks play have no GEMP card of their own (swccg-guild/work#1574).

  GEMP_FORK=<swccg-gemp> python3 version_backlog.py --work WORK [--hold-local FILE] OUT.tsv

WORK has the page copies of gemp_files.py (decks.json.gz, cards.json.gz); nothing is read from the wiki. The choice of the card is
that of the converter (gemp_version.pick). One row for each version page and side, the most played first:
  kind             none: GEMP has no card with this text. near: the converter takes a card whose text is at least 95% the same
                   A page in gemp-data/version-verdicts.tsv has been read and is not listed
  decks, copies    lists that link the page, and cards in them
  gemp, text       the card that stands in, and how much of its text is the same
  logged           an id of the page stands in docs/legacy-versions.md of swccg-gemp: looked at, most often "wording only"
  page has, gemp has   the words that differ
"""
import argparse, collections, difflib, os, re, sys
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True, type=Path)
    ap.add_argument("--hold-local", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args()
    os.environ.setdefault("GEMP_UPSTREAM", "/nonexistent")
    import gemp_files as F
    import regen_gemp_from_wiki as G
    gv = G.gv
    held = F.holds(a.hold_local) if a.hold_local else lambda i, t: False
    decks, cards = F.load(a.work / "decks.json.gz"), F.load(a.work / "cards.json.gz")
    docs = (Path(os.environ["GEMP_FORK"]) / "docs/legacy-versions.md").read_text("utf-8")
    logged = set(re.findall(r"(?<![\w.])\d+_\d+[a-z]*\d*", docs))
    use, example = collections.defaultdict(collections.Counter), {}
    for i, (t, _, x) in decks.items():
        side = G.side_of(x) or F.lead_side(t, x)
        if held(i, t) or not side:
            continue
        for r in (lambda p: p.deck + p.outside)(G.go.split_decklist(x)):
            c = (r.hint and cards.get(r.title + " (Dark)")) or cards.get(r.title) or cards.get(r.title.replace("•", "").strip())  # as regen's build()
            if c and c[1]:
                use[(c[0], side)][i] += r.qty
                example.setdefault((c[0], side), t)
    box = {v: f for v, f, _ in cards.values() if f}
    rows, state = [], collections.Counter()
    for (v, side), n in use.items():
        f = box[v]
        if (f.get("side") or side).strip().lower() not in (side.lower(), ""):
            continue
        p = gv.pick(v, f, side)
        words = gv.page_text(f)
        near = p.own and p.card_id and p.how != "verdict" and (gv.text_ratio(words, p.card_id) or 1) < 1
        state["near" if near else "own" if p.own else "none"] += 1
        if p.own and not near:
            continue
        theirs = max((list(g) for g in gv.class_texts(gv.class_of(p.card_id))), key=lambda g: gv.ratio(words, g) or 0) if p.card_id and gv.class_of(p.card_id) else []
        only = [" ".join(z) for z in ([], [])]
        if theirs:
            ops = [o for o in difflib.SequenceMatcher(None, words, theirs, autojunk=False).get_opcodes() if o[0] != "equal"]
            only = [" | ".join(" ".join(s[o[k]:o[k + 1]]) or "-" for o in ops) for s, k in ((words, 1), (theirs, 3))]
        r = gv.text_ratio(words, p.card_id) if p.card_id else None
        ids = gv.ids_of(f)
        rows.append(["near" if near else "none", len(n), sum(n.values()), v, side, f.get("set", ""), " ".join(ids), p.card_id or "", "" if r is None else "%.2f" % r,
                     "yes" if logged & set(ids) else "", only[0], only[1], p.how, example[(v, side)], "https://swccg.com/wiki/" + quote(v.replace(" ", "_"), safe="/:',!().;@$*")])
    rows.sort(key=lambda r: (r[0] == "near", -r[1], r[3]))
    a.out.write_text("\n".join("\t".join(str(c).replace("\t", " ").replace("\n", " ") for c in r) for r in
                               [["kind", "decks", "copies", "page", "side", "set", "page ids", "gemp", "text", "logged", "page has", "gemp has", "why", "example", "address"]] + rows) + "\n", "utf-8")
    print("versions in decks: %d with their own card, %d with a card whose text is nearly the same, %d without; %d of the last two logged" %
          (state["own"], state["near"], state["none"], sum(r[9] == "yes" for r in rows)))


if __name__ == "__main__":
    main()
