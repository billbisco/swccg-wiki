"""Checks of a saved line reading of a deck sheet against the wiki page, for the mistakes a name-by-name
comparison does not show. Pure functions, no network; README.md has the formats and the command line.

  COMBO       one of reading and page has a combo card, the other only a card that is half of it, or a link's
              label names a half of the combo it leads to (or the reverse)
  OWN-NAME    the reading is the exact title of a card, the page has another card ("Vader" and Darth Vader)
  SHARED-NAME the reading is a nickname that fits two or more cards ("Prepared Hunter", "Jedi Knight")
  V-COUNT     reading and page disagree on how many copies are the (V) card
  NOT-A-CARD  a link in the decklist whose target is no card page
"""
import collections
import re

LINK = re.compile(r"\{\{CardLink\|([^|}]+)(?:\|[^|}]*)?(?:\|label=([^}]*))?\}\}|\[\[([^\]|]+)(?:\|([^\]]*))?\]\]")
LINE = re.compile(r"^(?:<div[^>]*>)?\*+ *(?:(\d+) *x +)?(.*)$")
# brackets that only tell printings or versions apart; "(Prison)" or "(Special Edition persona only)" stay
PRINTING = re.compile(r" *\((?:V|AI|ALT|Light|Dark|Premiere|Special Edition|Coruscant|Cloud City|Reflections [^)]*|"
                      r"Virtual [^)]*|Decipher Errata[^)]*|PC (?:Errata )?\d[^)]*|Original|Revised|Remastered[^)]*|"
                      r"Defensive Shield|Premiere or Coruscant|\d\w\w Marker|Japanese[^)]*|Unlimited|Promotional[^)]*|Preview[^)]*)\)", re.I)
ODD = re.compile(r"\((?:AI|ALT)\)|Foil|Japanese|Playtest|Unlimited|Preview")

Card = collections.namedtuple("Card", "page title side type released virtual")


def norm(s):
    s = re.sub(r"''|•", "", s)
    s = PRINTING.sub("", s).split(" / ")[0].replace("...", " ").replace("\u2026", " ")
    s = s.lower().replace("é", "e").replace("&amp;", "&").replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"['’!?.]", "", s)).strip()


def halves(title):
    """The cards named by a combo title ("A & •B"); [] for a card that only has an ampersand in its name."""
    p = [x for x in re.split(r" & | &amp; ", re.sub(r"''", "", PRINTING.sub("", title)))]
    return [norm(x) for x in p] if len(p) > 1 else []


class Cards:
    """The version table: rows {page, title, side, type, released (ISO, '' unknown), virtual}."""

    def __init__(self, rows):
        self.page = {}
        self.same = collections.defaultdict(set)         # (side, short title) -> the one card written so
        self.by = collections.defaultdict(list)          # (side, normalised title) -> cards
        for r in rows:
            c = Card(r["page"], r.get("title") or r["page"], r.get("side", ""), r.get("type", ""),
                     r.get("released") or "", bool(r.get("virtual")))
            self.page[c.page] = c
            if ODD.search(c.page):
                continue
            for s in ("Dark", "Light") if c.side not in ("Dark", "Light") else (c.side,):
                self.by[(s, norm(c.title))].append(c)
        # "2-1B (Too-Onebee)" is also written "2-1B"
        for (s, k), cs in list(self.by.items()):
            short = norm(re.sub(r" *\([^()]*\)", "", cs[0].title))
            if short and short != k and (s, short) not in self.by:
                self.same[(s, short)].add(k)
        # a combo counts only when its halves are cards themselves ("Owen Lars & Beru Lars" is one card)
        self.combo = {}
        self.with_half = collections.defaultdict(set)
        for (s, k), cs in list(self.by.items()):
            h = halves(cs[0].title)
            if h and any((s, x) in self.by for x in h):
                self.combo[(s, k)] = h
                for x in h:
                    self.with_half[(s, x)].add(k)
        self.nick = collections.defaultdict(set)         # (side, name) -> titles it stands for
        for (s, k), cs in self.by.items():
            self.nick[(s, k)].add(k)
            t = PRINTING.sub("", re.sub(r"''|•", "", cs[0].title)).split(" / ")[0]
            if ", " in t and " & " not in t:
                self.nick[(s, norm(t.split(", ", 1)[1]))].add(k)

    def legal(self, side, k, date, virtual=None):
        return [c for c in self.by.get((side, k), ()) if (not date or c.released <= date)
                and (virtual is None or c.virtual == virtual)]

    def related(self, side, a, b):
        """a combo and one of its halves, in either order"""
        return b in self.combo.get((side, a), ()) or a in self.combo.get((side, b), ())


def resolve_dittos(lines):
    """[(name, ticked, is_ditto)] -> [(name, ticked)]. Most players tick the (V) box of the first copy only, so an
    empty box beside a ditto mark repeats the line above. Only for a player who ticks more dittos than they leave
    empty does an empty one mean the card without (V)."""
    tick = empty = 0
    above = False
    for name, t, ditto in lines:
        if ditto:
            if above:
                tick, empty = tick + bool(t), empty + (not t)
        else:
            above = bool(t)
    strict = tick > empty
    out, last = [], ("", False)
    for name, t, ditto in lines:
        if ditto:
            out.append((last[0], bool(t) if strict else bool(t) or last[1]))
        else:
            last = (name, bool(t))
            out.append(last)
    return out


def page_lines(text, cards):
    """[(count, link target or None, label, outside the deck)] of the Decklist section"""
    i = text.find("== Decklist")
    if i < 0:
        return []
    m = re.search(r"\n== ", text[i + 5:])
    out, outside = [], False
    for ln in text[i:i + 5 + m.start() if m else len(text)].split("\n"):
        if re.match(r"===? ?(?:Outside the deck|Defensive Shields)", ln):
            outside = True
        m2 = LINE.match(ln)
        if not m2 or not ln.lstrip("<").strip():
            continue
        k = LINK.search(m2[2])
        t = (k[1] or k[3]).strip().replace("_", " ") if k else None
        out.append((int(m2[1] or 1), t, ((k[2] or k[4] or t) if k else m2[2]).strip(), outside))
    return out


def link_flags(text, side, cards, ignore=re.compile(r"^:?(?:File|Media|Category|Image):", re.I)):
    out = []
    for n, target, label, _ in page_lines(text, cards):
        if target is None or ignore.match(target):
            continue
        c = cards.page.get(target)
        if not c:
            out.append(("NOT-A-CARD", label, target, ""))
            continue
        a, b = norm(label), norm(c.title)
        if a != b and cards.related(side, a, b) and cards.by.get((side, a)):
            out.append(("COMBO", label, target, "label and target are a combo and its half"))
    return out


def _key(name, side, cards, date, alias):
    """(normalised title, it is the title of a card of that time)"""
    k = norm(name)
    if " / " in name:                                    # "Sniper / Dark Strike" is a combo, "X / Y" an objective
        j = norm(name.replace(" / ", " & "))
        c = [q for q in cards.with_half.get((side, k), ()) if j.split()[:-1] and q.startswith(k + " ")]
        k = j if (side, j) in cards.combo else c[0] if len(c) == 1 and not cards.legal(side, j, date) else k
    if cards.legal(side, k, date):
        return k, True
    if len(cards.same.get((side, k), ())) == 1:
        return next(iter(cards.same[(side, k)])), True
    return alias.get(k, k), False


def compare(reading, text, side, cards, date="", alias=None, retitled=None):
    """reading: [(name, ticked)]. Flags (rule, name read, card on the page, why) for a person to look at on the
    sheet: a flag says that reading and page differ, not which of the two is right.
    alias: {nickname: title}, used only where the nickname is no card of its own; retitled: {old title: new title}."""
    retitled = {norm(a): norm(b) for a, b in (retitled or {}).items()}
    alias = {norm(a): norm(b) for a, b in (alias or {}).items()}
    page = collections.Counter()
    for n, target, label, _ in page_lines(text, cards):
        c = cards.page.get(target) if target else None
        page[(norm(c.title), c.virtual, target) if c else (norm(label), "(V)" in label, target or label)] += n
    left = page.copy()
    read = []
    for name, v in reading:
        k, own = _key(name.lstrip("?~"), side, cards, date, alias)
        read.append([name, bool(v), k, own, None])
    for same_v in (True, False):
        for r in read:
            if r[4]:
                continue
            for p in left:
                if left[p] and p[0] in (r[2], retitled.get(r[2])) and (not same_v or p[1] == r[1]):
                    r[4] = p
                    left[p] -= 1
                    break
    out = []
    for r in read:
        if r[4]:
            continue
        rest = [p for p in left if left[p]]
        combo = [p for p in rest if cards.related(side, r[2], p[0])]
        near = combo or [p for p in rest if set(p[0].split()) & set(r[2].split()) - {"the", "of", "a", "and", "with"}]
        p = max(near, key=lambda q: len(set(q[0].split()) & set(r[2].split())), default=None)
        if p:
            left[p] -= 1
        fits = cards.nick.get((side, r[2]), set())
        shown = p[2] if p else ""
        if combo:
            out.append(("COMBO", r[0], shown, "a combo and its half"))
        elif r[3]:
            out.append(("OWN-NAME", r[0], shown, "a card of that exact title exists"))
        elif len(fits) > 1:
            out.append(("SHARED-NAME", r[0], shown, "fits: " + "; ".join(sorted(fits))))
    # the page has the card the name fits, but another card answers to the same name
    for r in read:
        if r[4] is None:
            continue
        k = norm(r[0].lstrip("?~"))
        fits = {x for x in cards.nick.get((side, k), set()) if cards.legal(side, x, date)}
        if len(fits) > 1 and k != r[4][0] != retitled.get(k):
            out.append(("SHARED-NAME", r[0], r[4][2], "fits: " + "; ".join(sorted(fits))))
    want, have = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for r in read:
        if r[4]:
            want[r[4][0]][r[1]] += 1
            have[r[4][0]][r[4][1]] += 1
    for k in want:
        if want[k] != have[k] and all(cards.legal(side, k, date, x) for x in (True, False)):
            out.append(("V-COUNT", k, "", "(V) on the sheet %d of %d, on the page %d" % (
                want[k][True], sum(want[k].values()), have[k][True])))
    return out


def check(title, reading, text, cards, date="", alias=None, side="", retitled=None):
    side = side or {"LS": "Light", "DS": "Dark"}.get((re.search(r"\b(LS|DS)\b", title) or [0, ""])[1], "")
    r = [tuple(x[:2]) for x in (resolve_dittos(reading) if reading and len(reading[0]) > 2 else reading)]
    return link_flags(text, side, cards) + (compare(r, text, side, cards, date, alias, retitled) if r else [])
