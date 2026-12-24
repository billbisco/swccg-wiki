#!/usr/bin/env python3
"""Generate the wiki article "Card Credits" (swccg-guild/work#101).

    python3 gen_card_credits.py --labels card_labels.json --cards cards.jsonl --names card_credits_names.json \
        --pages card_credits_pages.json --commit 0bc4377d9dd48a... --date 2026-12-24 -o Card_Credits.wiki

Inputs
  card_labels.json          the printed labels of every PC card (billbisco/swccg-gemp, #100)
  cards.jsonl               one {"t": title, "f": {{{Card}} fields}} per wiki card article (dump_card_fields.py)
  card_credits_names.json   printed line -> [heading, credit type]; heading -> person page; "See also" pairs
  card_credits_pages.json   label row -> card article, used when no article's credit field matches the line

A row is one credit line on one card. Lines that only a wiki card article records (an earlier or later printing with a
different credit, or an alternate image added since the label data) get their own row, linked to that printing.
A new printed line stops the run until it is added to card_credits_names.json. Same input, same output.
"""
import argparse, collections, html, json, re, sys, unicodedata
F = ("concept_credit", "art_credit", "dedication")
TYPES = ["Concept", "Image", "Featured in image", "In memory"]

def fold(s): return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
def strip(s):
    s = re.sub(r"<ref[^>]*/>|<ref.*?</ref>|<ref.*$|</?nowiki>|<!--.*?-->", "", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+ ([^\]]*)\]", r"\1", s)
    s = re.sub(r"''+|<br ?/?>", " ", s).replace("&nbsp;", " ")
    s = html.unescape(s).replace(" (printed on the slip)", "")
    return re.sub(r"\s+", " ", s).strip()
def norm(s): return re.sub(r"[^\w]+", " ", s.lower()).strip()
def core(t):
    t = html.unescape(t).replace("№", "#")
    while (u := re.sub(r"\s*\([^()]*\)", "", t)) != t: t = u
    return re.sub(r"[^a-z0-9]+", " ", fold(t).lower()).strip()
def is_ai(t): return bool(re.search(r"\((?:[^)]*\b)?(?:ALT|AI)\b", t))
def skey(s): return re.sub(r"[^a-z0-9 ]", "", fold(s).lower()).strip(), s
def nw(s): return f"<nowiki>{s}</nowiki>" if re.search(r"https?://", s) else s

def set_name(key, v):
    m = re.search(r"/cards/(?:legacy/)?([^/]+)/", v["image"])[1]
    m = re.sub(r"-(Light|Dark)$", "", m)
    if m == "VirtualBlockDS": return "Virtual Shields"
    if m == "VirtualPremium" or key.startswith("301_"): return "Virtual Premium"
    if (x := re.match(r"VirtualBlock(\d+)$", m)): return f"Virtual Block {x[1]}"
    return f"Virtual Set {int(key.split('_')[0]) - 200}"
def set_link(s): return s if s == "Virtual Premium" else f"[[{s}]]"

def main():
    ap = argparse.ArgumentParser()
    for a in ("labels", "cards", "names", "pages", "commit", "date"): ap.add_argument("--" + a, required=True)
    ap.add_argument("-o", required=True); a = ap.parse_args()
    L = json.load(open(a.labels, encoding="utf-8"))["cards"]
    N = json.load(open(a.names, encoding="utf-8")); PG = json.load(open(a.pages, encoding="utf-8"))
    cards = {}
    for l in open(a.cards, encoding="utf-8"):
        d = json.loads(l); cards[d["t"]] = d["f"]
    by_norm = {}
    for ln in list(N["lines"]) + list(N["tools"]): by_norm.setdefault(norm(ln), ln)
    prints = collections.defaultdict(list)          # (core, ai, line) -> card articles that print it
    for t in sorted(cards):
        if "(Playtest" in t: continue
        for f in F:
            v = strip(cards[t].get(f) or "")
            if v: prints[core(t), is_ai(t), norm(v)].append((t, v))
    rows, covered, noart = [], set(), []
    for k, v in L.items():
        back = k.endswith("_BACK")
        for f in F:
            ln = v.get(f)
            if not ln: continue
            s = set_name(k, v); key = core(v["title"]), is_ai(v["title"]), norm(ln)
            seed = PG.get(v["title"] + ("|back" if back else "") + "|" + ln + "|" + s)
            c = [t for t, _ in prints.get(key, [])]
            same = [t for t in c if strip(cards[t].get("set") or "") == s or (s == "Virtual Premium" and strip(cards[t].get("set") or "") == "Virtual Set P")]
            if seed in c: page = seed
            elif same or c: page = min(same or c, key=lambda t: (len(t), t))
            else: page = seed if seed in cards else None
            if not page: noart.append((v["title"], s, ln))
            covered.add(key); rows.append((N.get("card_titles", {}).get(k, v["title"]), back, s, ln, page))
    extra = 0
    for key in sorted(prints):
        if key in covered: continue
        t, v = min(prints[key], key=lambda x: (len(x[0]), x[0])); f = cards[t]
        s = strip(f.get("set") or "") or (re.search(r"\((Virtual Set [^)]*)\)", t) or [0, ""])[1]
        s = "Virtual Premium" if s == "Virtual Set P" else s
        lab = next((r[0] for r in rows if core(r[0]) == key[0] and is_ai(r[0]) == key[1]), None)
        if not lab:
            lab = strip(f.get("title") or t).replace(" ,", ","); b = next((r[0] for r in rows if core(r[0]) == key[0]), None)
            b = b or next((x["title"] for x in L.values() if core(x["title"]) == key[0]), None)
            m = re.match(r"[•◇<>]+", b) if b else None
            if m: lab = m[0] + lab.lstrip("•")
        rows.append((lab, False, s, v, t)); extra += 1
    people = collections.defaultdict(set); tools = collections.defaultdict(set); unknown = set()
    for r in rows:
        ln = r[3] if r[3] in N["lines"] or r[3] in N["tools"] else by_norm.get(norm(r[3]))
        if ln in N["tools"]: tools[N["tools"][ln]].add(r)
        elif ln in N["lines"]:
            for h, ty in N["lines"][ln]: people[h].add((ty,) + r)
        else: unknown.add((r[4], r[3]))
    if unknown: sys.exit("New printed lines, add them to card_credits_names.json:\n" + "\n".join(map(str, sorted(unknown))))
    def card(lab, back, s, page):
        d = lab.replace("<", "&lt;").replace(">", "&gt;")
        x = (d + "<sup>no article found</sup>") if not page else f"[[{page}]]" if page == d else f"[[{page}|{d}]]"
        return x + (" (back)" if back else "") + (f" ({set_link(s)})" if s else "")
    C = a.commit; W = f"https://raw.githubusercontent.com/billbisco/swccg-gemp/{C}/"
    LF = "src/gemp-swccg-cards/src/main/resources/card_labels.json"
    ar = N.get("preserved", {})
    pc = lambda f: f" Preserved copy: [https://web.archive.org/web/{ar[f]}/{W}{f} Internet Archive]." if ar.get(f) else ""
    o = [f"""The '''card credits''' are the small printed lines on [[Players Committee]] [[Virtual cards]] that recognize the people and groups who contributed to a card: the person or group whose image the card uses ("Image courtesy of …"), the person or group who first proposed the card ("Original concept by …", often with the tournament or award where the concept was won), and the people a card is dedicated to ("In memory of …"). [[Decipher]]'s cards print no such credits; their pictures are film stills.

The list below gives everyone credited, alphabetically, with each card that credits them, the card's set and the credit as it is printed.<ref name="labels">[{W}{LF} card_labels.json] in billbisco/swccg-gemp (commit {C[:9]}): the printed labels of every Players Committee Virtual card, transcribed from the PC's card images.{pc(LF)}</ref><ref name="pcimages">Players Committee card images at res.starwarsccg.org (Virtual Sets 0–27, Virtual Premium and alternate images at 745 × 1039; Virtual Blocks 1–9 and Virtual Shields at 350 × 490), the source the card label data was read from. Each card's article shows its image, and the articles of earlier and later printings show theirs.</ref>

== How to read this list ==
* Names are written exactly as printed. Where a credit names several people or groups, each has their own entry, and the card's row shows the whole printed line.
* Headings leave out a leading "the" and any site or handle that says where the work can be found ("@ ArtStation", "on DeviantArt", a web address).
* Names printed differently have separate headings, linked by "See also" where they may be the same person or group.
* A card whose credit line changed between printings has a row for each line, linked to a printing that carries it.
* Credit types: '''Concept''' ("Original concept by …"), '''Image''' ("Image courtesy of …" and similar), '''Featured in image''' (a person shown in a credited photo), '''In memory''' ("In memory of …").

== Contents by letter =="""]
    heads = sorted(people, key=skey)
    let = lambda h: (lambda c: c.upper() if c.isalpha() else "#")((skey(re.sub(r"^https?://", "", h))[0] or "#")[0])
    # headings that start with a digit or a bracketed letter come first, under "#"
    let2 = lambda h: "#" if h.startswith("(") else let(h)
    heads.sort(key=lambda h: (let2(h) != "#", let2(h), skey(re.sub(r"^https?://", "", h))))
    letters = list(dict.fromkeys(let2(h) for h in heads))
    o.append(" · ".join(f"[[#Letter {x}|{x}]]" for x in letters) + " · [[#Image tools and sources|Other]]\n\n== People and groups ==")
    seen = set()
    for h in heads:
        R = people[h]; ty = [t for t in TYPES if any(r[0] == t for r in R)]; n = len({(r[1], r[2], r[3]) for r in R})
        if let2(h) not in seen: seen.add(let2(h)); o.append(f'<span id="Letter {let2(h)}"></span>')
        o.append(f"=== {nw(h)} ===")
        p = N["person_page"].get(h)
        art = "" if not p else f" Article: [[{p}]]." if p == h or norm(p) != norm(h) else f" Article: [[{p}|{h}]]."
        o.append(f"''{', '.join(ty)}; {n} card{'s' * (n != 1)}.{art}''")
        sa = [x for x in N["see_also"].get(h, []) if x in people]
        if sa: o.append("''See also: " + ", ".join(f"[[#{x}|{x}]]" for x in sa) + ".''")
        for t, lab, back, s, ln, page in sorted(R, key=lambda r: (skey(r[1]), r[3], r[2], r[4], TYPES.index(r[0]))):
            o.append(f'* {card(lab, back, s, page)} – {t}: "{nw(ln)}"')
        o.append("")
    o.append("== Image tools and sources ==\nThese image lines name a tool, a photo site or no one, so they have no person entry.\n")
    for h in sorted(tools, key=skey):
        o.append(f"=== {h} ===")
        for lab, back, s, ln, page in sorted(tools[h], key=lambda r: (skey(r[0]), r[2], r[1])): o.append(f'* {card(lab, back, s, page)}: "{ln}"')
        o.append("")
    lines = len(rows)
    o.append(f"== References ==\n<references />\n\n<!-- Last generated {a.date} by gen_card_credits.py from card_labels.json (swccg-gemp commit {C[:9]}) and the credit fields of the wiki's card articles: {len(people)} people and groups, {lines} printed credit lines ({extra} from other printings and newer alternate images). Edit the card data, not this page. -->\n\n[[Category:Players Committee]]")
    open(a.o, "w", encoding="utf-8", newline="\n").write("\n".join(o))
    print(f"{len(people)} people, {lines} lines, {extra} extra, {sum(map(len, people.values()))} rows; no article: {noart}")
    missing = sorted(h for h in people if h not in N["person_page"]); print(len(missing), "headings without a person page:", missing)
if __name__ == "__main__": main()
