#!/usr/bin/env python3
"""Do the set pages and errata tables give the same words as the card pages?  Read only: it saves nothing.

Set pages (one table row per card) and Template:Card errata/... (one column per version) keep their own copy of a card's
game text and lore. This program compares each copy with the article of that same printing and lists what differs.
It can't tell which side is right: look at the picture of the card before you correct anything.

  python3 word_copies.py "Hoth Limited" "Revised Hoth"      some set pages
  python3 word_copies.py --category "Decipher sets"         every set page in a category
  python3 word_copies.py --errata                           every shared errata table
  options: --out FILE.tsv (every difference), --cache FILE.json (keep the page texts, to run again without the wiki)

Straight and curly quotation marks count as equal, and so do the minus signs. Links, bold, italics, references and
highlights are left out. A difference is WORDS, or MARKS when only capitals, punctuation or spaces differ.
A copy that ends with … gives only the start; that start must be right.
EMPTY: the copy has no text. NOPAGE: no card article is linked, or it has no such text.
"""
import argparse, collections, difflib, html, json, re, sys, time, urllib.parse, urllib.request
API = "https://swccg.com/wiki/api.php"
Diff = collections.namedtuple("Diff", "kind where card field copy page")
FIELDS = {"game text": "game_text", "lore": "lore"}          # column or row heading -> field of Template:Card


def plain(t):
    """Wikitext as the reader sees it, with one kind of quotation mark, dash and space."""
    t = re.sub(r"<!--.*?-->", "", t or "", flags=re.S)
    t = re.sub(r"<ref\b[^>]*/>|<ref\b.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"'{5}|'{3}|''", "", t.replace("{{!}}", "|"))          # before highlights are opened: ''a''{{..|''b''}}
    old = None
    while old != t:
        old = t
        t = re.sub(r"\{\{\s*(?:Errata hl|Mystery)\s*\|(?:1=)?((?:[^{}]|(?<!\{)\{[^{}]*\})*)\}\}", r"\1", t)
        t = re.sub(r"\[\[(?:File|Image):[^\[\]]*\]\]", "", t)
        t = re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]|]*)\]\]", r"\1", t)
    t = html.unescape(re.sub(r"<br\s*/?>|</?p>", " ", t))
    t = re.sub(r"</?(?:nowiki|span|small|div|u|i|b|em|strong|sup|sub|abbr|poem)\b[^<>]*>", "", t)
    t = t.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2212: "-", 0x2013: "-", 0x2011: "-", 0xA0: " "})
    return re.sub(r"\s+", " ", t).strip()


def words(t):
    """plain() without the headings of an Objective, and with one form of the side labels of a location. A label with no
    text after it is left out."""
    t = plain(" ".join(sides(t or "")))
    t = re.sub(r"(?<![\w'])(Light|Dark|LIGHT|DARK)(?: [Ss]ide)?(?: \(printed\))?:", lambda m: m[1].title() + " Side:", t)
    t = re.sub(r"(?:Light|Dark) Side:[\s-]*(?=(?:Light|Dark) Side:|$)", "", t).strip()
    m = re.fullmatch(r"(Dark Side:.*?)\s*(Light Side:.*)", t)
    return m[2] + " " + m[1] if m else t                         # the order of the two sides says nothing


def sides(t):
    """[whole text], or the two sides of an Objective without their headings ('0 side — Name')."""
    p = re.split(r"'''(?:[07][ -]|Front |Back )side [—–-] .*?'''", t)
    return p[1:] if len(p) > 2 else [t]


def best(copy, page):
    """The side of the card that this copy gives."""
    p = sides(page)
    if len(p) == 1 or len(sides(copy)) > 1: return " ".join(p).strip()
    return max(p, key=lambda x: difflib.SequenceMatcher(None, words(copy), words(x), autojunk=False).ratio())


def field(text, name):
    """One field of Template:Card, or None."""
    m = re.search(r"^\|[ \t]*%s[ \t]*=(.*(?:\n(?!\||\}\}).*)*)" % re.escape(name), text or "", re.M)
    return m and m[1].strip()


def cells(row):
    """Cells of one table row. || inside a link, template or nowiki is no border."""
    out, cur, depth, i, raw = [], "", 0, 0, False
    while i < len(row):
        two = row[i:i + 2]
        if row.startswith("<nowiki>", i): raw = True
        if row.startswith("</nowiki>", i): raw = False
        if not raw and two in ("[[", "{{"): depth += 1; cur += two; i += 2; continue
        if not raw and two in ("]]", "}}"): depth = max(0, depth - 1); cur += two; i += 2; continue
        if not raw and not depth and (two in ("||", "!!") or (row[i] == "\n" and row[i + 1:i + 2] in ("|", "!"))):
            out.append(cur); cur = ""; i += 2; continue
        cur += row[i]; i += 1
    return [re.sub(r"^\s*(?:(?:style|class|colspan|rowspan|width|align|valign|data-[\w-]+)\s*=\s*(?:\"[^\"]*\"|\S+)\s*)+\|(?!\|)", "", c).strip()
            for c in out + [cur]]


def tables(text):
    """(heading cells, [row cells]) for each simple table. The first ! line is the heading."""
    for t in re.findall(r"^\{\|.*?^\|\}", text, re.M | re.S):
        head, body = None, []
        for r in re.split(r"^\|-.*$", t, flags=re.M)[0:]:
            r = re.sub(r"^\{\|.*$|^\|\+.*$|^\|\}$", "", r, flags=re.M).strip("\n")
            if not r.strip(): continue
            c = cells(r[1:])
            if r[0] == "!" and head is None: head = [plain(x) for x in c]
            else: body.append(c)
        if head: yield head, body


def target(cell):
    """Title of the first article linked in a cell."""
    m = re.search(r"\[\[(?!File:|Image:|Category:|:)([^\[\]|#]+)", cell)
    return m and html.unescape(m[1]).replace("_", " ").strip()


def set_rows(text):
    """(card article, {field: copy}) for each card row of a set page."""
    for head, body in tables(text):
        low = [h.lower() for h in head]
        if "card" not in low or not any(f in low for f in FIELDS): continue
        for c in body:
            if len(c) <= low.index("card"): continue
            yield target(c[low.index("card")]), {n: c[low.index(h)] if low.index(h) < len(c) else "" for h, n in FIELDS.items() if h in low}


def errata_columns(text):
    """(version article, {field: copy}) for each column of an errata table."""
    for head, body in tables(text):
        if not any("Errata col" in h for h in head): continue
        pages = [re.search(r"page=([^|{}]+)", h) for h in head]
        rows = {plain(c[0]).lower(): c for c in body}
        for i, p in enumerate(pages):
            got = {}
            for h, n in FIELDS.items():                          # a dash: the same as in the column before
                j = i
                while h in rows and j > 1 and j < len(rows[h]) and plain(rows[h][j]) in ("—", "-"): j -= 1
                if h in rows and j < len(rows[h]): got[n] = "" if plain(rows[h][j]).lower() in ("none", "—") else rows[h][j]
            if p: yield p[1].strip(), got


def kind(a, b):
    """None when both read the same, else MARKS or WORDS."""
    a, b = words(a), words(b)
    if a == b: return None
    w = lambda t: re.findall(r"[^\W_]+|[+<>=▲▼•]|-(?=\d)", t.lower())
    return "MARKS" if "".join(w(a)) == "".join(w(b)) else "WORDS"


def compare(where, copies, pages):
    """[(Diff or None)] for each copy. pages: {title: wikitext}."""
    for card, got in copies:
        for name, copy in got.items():
            text = pages.get(card); own = (field(text, "printed_" + name) or field(text, name)) if text else None
            if not own and not plain(copy): continue
            if not text or not own: yield Diff("NOPAGE", where, card or "", name, copy, own or "")
            elif not plain(copy): yield Diff("EMPTY", where, card, name, copy, own)
            else:
                own = best(copy, own); k = kind(copy, own)
                if plain(copy).endswith("…") and words(own).startswith(words(copy)[:-1]): k = None     # the start of it, on purpose
                yield Diff(k, where, card, name, copy, own) if k else None


def changes(a, b):
    """The differing words: 'copy => page; ...'"""
    a, b = words(a).split(), words(b).split(); s = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return "; ".join("%s => %s" % (" ".join(a[i:j]) or "-", " ".join(b[k:l]) or "-") for o, i, j, k, l in s.get_opcodes() if o != "equal")


class Wiki:
    """Reads page texts through the API, 50 at a time and a second apart."""
    def __init__(self, cache=None):
        self.file, self.text = cache, {}
        if cache:
            try: self.text = json.load(open(cache, encoding="utf-8"))
            except FileNotFoundError: pass

    def call(self, **p):
        more = {}
        while True:
            q = urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": 2, **p, **more}).encode()
            req = urllib.request.Request(API, q, {"User-Agent": "swccg-wiki-word-copies/1.0"})
            r = json.load(urllib.request.urlopen(req, timeout=120)); time.sleep(1)
            if "error" in r: raise RuntimeError(r["error"])
            yield r["query"]
            if "continue" not in r: return
            more = r["continue"]

    def titles(self, **p):
        return [x["title"] for q in self.call(**p) for x in q[p["list"]]]

    def read(self, titles):
        need = sorted({t for t in titles if t and t not in self.text})
        for i in range(0, len(need), 50):
            for q in self.call(prop="revisions", rvprop="content", rvslots="main", titles="|".join(need[i:i + 50])):
                back = {n["to"]: n["from"] for n in q.get("normalized", [])}
                for p in q["pages"]:
                    if p.get("revisions"):
                        for t in {p["title"], back.get(p["title"], p["title"])}: self.text[t] = p["revisions"][0]["slots"]["main"]["content"]
        if self.file and need: json.dump(self.text, open(self.file, "w", encoding="utf-8"), ensure_ascii=False)
        return self.text


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("pages", nargs="*"); a.add_argument("--category", action="append", default=[]); a.add_argument("--errata", action="store_true")
    a.add_argument("--out"); a.add_argument("--cache"); o = a.parse_args()
    w = Wiki(o.cache); todo = list(o.pages)
    for c in o.category: todo += w.titles(list="categorymembers", cmtitle="Category:" + c, cmlimit="max", cmnamespace=0)
    if o.errata: todo += w.titles(list="allpages", apnamespace=10, apprefix="Card errata/", aplimit="max")
    if not todo: a.error("name a page, --category or --errata")
    w.read(todo); found = {}
    for t in dict.fromkeys(todo):
        x = w.text.get(t, ""); found[t] = list(errata_columns(x) if t.startswith("Template:") else set_rows(x))
    w.read(c for v in found.values() for c, _ in v)
    out = []; total = collections.Counter()
    for t, v in found.items():
        res = list(compare(t, v, w.text)); n = collections.Counter(d.kind if d else "same" for d in res)
        total.update(n); out += [d for d in res if d]
        if v and not o.errata: print("%-60s %4d rows  %s" % (t, len(v), dict(n)))
    print("ALL", sum(len(v) for v in found.values()), "copies of cards;", dict(total))
    if o.out:
        with open(o.out, "w", encoding="utf-8") as f:
            f.write("kind\twhere\tcard\tfield\tcopy => card page\n")
            for d in out: f.write("\t".join([d.kind, d.where, d.card, d.field, changes(d.copy, d.page)]) + "\n")
    return 1 if out else 0


if __name__ == "__main__": sys.exit(main())
