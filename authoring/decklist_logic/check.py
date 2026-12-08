"""Logic audit of transcribed decklists (swccg-guild/work#1545).

  python3 check.py --decks scan_decks.json --cards cards.json --universe cards.jsonl --events event_dates.json \
      --out flags.tsv [--shards DIR]

  decks.json   {page title: {"text": wikitext, "revid": n}} (all Category:Decklists pages; only transcribed ones
               are checked)
  cards.json   cards.fetch() output for the link targets (linked page infobox fields, game text)
  cards.jsonl  every card page (page, title, side, type, set, versions, released) for families and titles
  events.json  {event page: {"date": ISO}}
"""
import argparse
import collections
import difflib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parse  # noqa: E402
import rules  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SCOMP = [os.path.join(HERE, "..", "scomp-Dark.json"), os.path.join(HERE, "..", "scomp-Light.json")]


class Universe:
    def __init__(self, rows, scomp_cards=()):
        self.rows = rows
        self.fam = collections.defaultdict(list)
        self.titles = collections.defaultdict(set)      # side -> norm base titles
        self.disp = {}
        self.names = collections.defaultdict(list)       # side -> raw titles (for persona lookup)
        self.by_title = collections.defaultdict(list)    # (side, norm title without (V)) -> rows
        for r in rows:
            if not re.search(r"\((AI|ALT|Japanese|Foil|Oversized|Numbered|Premium)\)", r["page"]):
                k = rules.norm_title(re.sub(r"\s*\(V\)", "", rules.base_title(r.get("title") or r["page"])))
                self.by_title[(r.get("side"), k)].append(r)
            side = r.get("side")
            if r.get("versions"):
                self.fam[(r["versions"], side)].append(r)
            t = r.get("title") or r["page"]
            for x in (t, r["page"]):
                b = rules.norm_title(rules.base_title(x))
                self.titles[side].add(b)
                self.disp.setdefault(b, rules.base_title(x))
            self.names[side].append(rules.unwiki(t))
        self.scomp = {}
        for c in scomp_cards:
            side = c.get("side")
            t = rules.norm_title(c["front"].get("title", ""))
            self.scomp.setdefault((side, t), c)
            self.titles[side].add(t)
            self.disp.setdefault(t, rules.unwiki(c["front"].get("title", "")).replace("•", ""))

    def family(self, w, side):
        k = (w.get("versions"), side)
        if w.get("versions") and k in self.fam:
            return self.fam[k]
        return [w]

    def same_title(self, title, side):
        return self.by_title.get((side, rules.norm_title(re.sub(r"\s*\(V\)", "", rules.base_title(title)))), [])

    def persona_on_side(self, looks, side):
        other = {"Light": "Dark", "Dark": "Light"}.get(side)
        rxs = [re.compile(r"(?<![\w-])" + re.escape(x) + r"(?![\w-])") for x in looks]
        mine = any(r.search(n) for n in self.names.get(side, []) for r in rxs)
        theirs = any(r.search(n) for n in self.names.get(other, []) for r in rxs)
        return mine and not theirs

    def is_title(self, name, side):
        t = rules.norm_title(name)
        sides = [side] if side else list(self.titles)
        # new Players Committee cards with no Decipher original have "(V)" in the wiki title only (Black Leader (V),
        # Jedi Survivor (V), Galen, Secret Apprentice (V)): the bare printed title is a card title too (work#1545)
        t_v = rules.norm_title(name + " (V)")
        return any(t in self.titles[s] or rules.norm_title(re.sub(r"\s*\(V\)$", "", name)) in self.titles[s]
                   or t_v in self.titles[s] for s in sides)

    def near(self, name, side, n=3):
        t = rules.norm_title(name)
        pool = self.titles.get(side) or set().union(*self.titles.values())
        return [self.disp.get(x, x) for x in difflib.get_close_matches(t, list(pool), n=n, cutoff=0.6)]

    def display(self, t):
        return self.disp.get(t, t)

    def scomp_for(self, side, title):
        t = rules.norm_title(title)
        return self.scomp.get((side, t)) or self.scomp.get((side, rules.norm_title(re.sub(r"\s*\(V\)", "", title))))


def load_universe(path):
    rows = [json.loads(l) for l in open(path)]
    sc = []
    for p in SCOMP:
        if os.path.exists(p):
            sc += json.load(open(p))["cards"]
    return Universe(rows, sc)


def event_date(deck, events):
    e = events.get(deck.event) or {}
    return e.get("date") or deck.date or deck.year


def build_view(deck, cards, universe):
    view = []
    for l in deck.lines:
        w = cards.get(l.dest) if l.dest else None
        if w is None or "type" not in w:
            # no card page: scomp data of the shown title still lets the other rules run
            sc = universe.scomp_for(deck.side, rules.base_title(l.shown)) if l.shown else None
            view.append((l, rules.CardData(None, sc) if sc else None))
            continue
        sc = universe.scomp_for(w.get("side"), w.get("title") or l.shown)
        view.append((l, rules.CardData(w, sc)))
    return view


def frequencies(decks, cards):
    freq = collections.Counter()
    for d in decks:
        seen = set()
        for l in d.deck_lines():
            w = cards.get(l.dest) if l.dest else None
            t = rules.norm_title(rules.base_title((w or {}).get("title") or l.shown))
            seen.add((d.side, t))
        freq.update(seen)
    return freq


def check_deck(deck, cards, universe, events, freq, ed=None):
    view = build_view(deck, cards, universe)
    ed = ed or event_date(deck, events)
    out = []
    out += rules.rule_requirements(deck, view, universe)
    out += rules.rule_objective(deck, view)
    out += rules.rule_side(deck, view)
    out += rules.rule_counts(deck, view)
    out += rules.rule_dates_pool(deck, view, universe, ed)
    out += rules.rule_titles(deck, view, universe, freq)
    return out


class LintContext:
    """Card data for decklist_lint.py --logic (AC3 of work#1545): one page at a time, no network.
    cards: cards.fetch() output ({link target: infobox fields}); universe: cards.jsonl rows (optional; without it the
    linked pages themselves are the universe, so NO-SUCH-CARD / CARD-AFTER-EVENT only see those)."""

    def __init__(self, cards: dict, universe_rows=None, events=None):
        self.cards = cards
        rows = universe_rows if universe_rows is not None else [dict(v, page=v.get("page", k)) for k, v in cards.items()]
        sc = []
        for p in SCOMP:
            if os.path.exists(p):
                sc += json.load(open(p))["cards"]
        self.universe = Universe(rows, sc)
        self.events = events or {}

    @classmethod
    def load(cls, cards_path, universe_path=None, events_path=None):
        rows = [json.loads(l) for l in open(universe_path)] if universe_path else None
        ev = json.load(open(events_path)) if events_path else None
        return cls(json.load(open(cards_path)), rows, ev)


# rules owned elsewhere (reported by decklist_lint.py's own checks): VERSION-AFTER-EVENT, WRONG-SIDE
LINT_SKIP = {"VERSION-AFTER-EVENT", "OTHER-SIDE"}


def lint_page(title: str, text: str, ctx: "LintContext", event_date_iso: str = "") -> list:
    """['LOGIC-<RULE>  reason', ...] for one transcribed decklist page (a page with == Scan ==); [] otherwise.
    NEAR-MISS needs play counts over many decks, so it is not run here."""
    if not parse.is_transcribed(text):
        return []
    d = parse.parse(title, text)
    view = build_view(d, ctx.cards, ctx.universe)
    ed = event_date_iso or event_date(d, ctx.events)
    fl = []
    fl += rules.rule_requirements(d, view, ctx.universe)
    fl += rules.rule_objective(d, view)
    fl += rules.rule_counts(d, view)
    fl += rules.rule_dates_pool(d, view, ctx.universe, ed)
    fl += [f for f in rules.rule_titles(d, view, ctx.universe, collections.Counter()) if f.rule != "NEAR-MISS"]
    return [f"LOGIC-{f.rule}  line {f.lineno}: {f.reason}" for f in fl if f.rule not in LINT_SKIP]


SYSTEMIC_RULES = {"CARD-AFTER-EVENT", "NOT-IN-POOL", "REQ-DEPLOY"}


def mark_systemic(flags, n=4):
    """The same card flagged by the same date / pool / requirement rule in n+ decks (or 3+ decks of one event) is
    almost always card data (a set date, a pool, a later text) rather than one transcriber's misreading: those
    flags become <RULE>-PATTERN, are not sharded, and are listed for a one-off data check."""
    by = collections.defaultdict(list)
    for d, f in flags:
        if f.rule in SYSTEMIC_RULES:
            by[(f.rule, rules.norm_title(rules.base_title(f.shown or f.dest)))].append((d, f))
    for (rule, _), fs in by.items():
        ev = collections.Counter(d.event for d, _ in fs)
        if len(fs) >= n or max(ev.values()) >= 3:
            for _, f in fs:
                f.rule += "-PATTERN"
                f.sharded = False
                f.reason += f" [same flag on {len(fs)} decks: likely card data, not this sheet]"


def scan_ref(deck):
    s = deck.scans[0] if deck.scans else ""
    p = deck.pdfs[0] if deck.pdfs else ""
    m = re.search(r"<ref>Page (\d+) of", deck.text)
    return s, (f"{p} p{m.group(1)}" if p and m else p)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--decks", required=True)
    ap.add_argument("--cards", required=True)
    ap.add_argument("--universe", required=True)
    ap.add_argument("--events", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", help="check only this page title")
    a = ap.parse_args(argv)
    D = json.load(open(a.decks))
    cards = json.load(open(a.cards))
    universe = load_universe(a.universe)
    events = json.load(open(a.events))
    decks = [parse.parse(t, v["text"]) for t, v in D.items() if parse.is_transcribed(v["text"])]
    freq = frequencies(decks, cards)
    rows = []
    flags = []
    for d in decks:
        if a.only and d.title != a.only:
            continue
        for f in check_deck(d, cards, universe, events, freq):
            flags.append((d, f))
    mark_systemic(flags)
    for d, f in flags:
        scan, pdf = scan_ref(d)
        rows.append([f.page, str(f.lineno), f.rule, f.reason, scan, pdf, d.event, event_date(d, events),
                     "1" if f.sharded else "0"])
    with open(a.out, "w") as fh:
        fh.write("page\tline\trule\treason\tscan\tpdf\tevent\tevent_date\tshard\n")
        for r in rows:
            fh.write("\t".join(x.replace("\t", " ") for x in r) + "\n")
    c = collections.Counter(r[2] for r in rows)
    print(len(decks), "transcribed decks;", len(rows), "flags;", dict(c), file=sys.stderr)


if __name__ == "__main__":
    main()
