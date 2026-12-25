#!/usr/bin/env python3
"""Drafts of decklist pages from the decks that a finished GEMP event has made public.

  python3 gemp_event_drafts.py --list                                    the finished events GEMP has decks of
  python3 gemp_event_drafts.py --event ID [--page "WIKI EVENT PAGE"] [--prefix "2027 GEMPC"] --out DIR

It reads GEMP's public addresses (deck/find, deck/found, tournament/ID, lr-event/ID) and the wiki, one request a second, and writes
files only. It has no sign-in and never writes to the wiki.

--page     the event's page on the wiki. Without it the name of the event in GEMP is taken, and reported when there is no such page.
--prefix   what the page titles begin with; without it the title of the event page. Title: PREFIX PLAYER DS|LS DECK
--players  a file "GEMP name<TAB>wiki page" for players the wiki does not tell apart by itself. The page must exist.
--gemp     a swccg-gemp checkout: also has the wiki's own converter (gemp_version.py) turn each linked page back into a card id.
--from     a folder "source" of an earlier run, or a fixture: GEMP is not asked.
--cache    a folder for what the wiki answered, for a second run on the same day.

DIR gets
  pages/*.wiki         one text per deck
  event-table.wiki     the table for the event page
  report.md            everything that is not certain, and how each player and card version was decided
  batch.tsv, base_revids.json   the pages without an open question, for wiki_api_apply.py, each marked "new page": it then refuses to overwrite one
  source/              GEMP's answers as received

What is read from where
  * Card id -> page: the wiki's own address Card:<id> (card_links/). That is the text GEMP plays: often a later page than
    "NAME (V)", which is the first text (id with o). Where the same text came out again as a card before the event (the D-E1 cards of
    Decipher's errata), the latest such card is linked, as on the pages made by hand (version-dates.json). Slips are no cards, and a
    printing with a GEMP id of its own (Reflections Gold) is another card.
  * Type heading, shown name, picture: the {{Card}} of that page.
  * Player -> page: only when one page of the wiki says that this GEMP handle is that person's. A name that merely looks alike is no proof.
  * What the source does not say is left out or shown as GEMP has it, and is in the report.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "src"), str(HERE.parent)]
os.environ.setdefault("DECKS_DIR", "/nonexistent")  # src/parse.py wants it at import; nothing is read from it here
import decklist_outside as do  # noqa: E402
import parse as wiki_parse  # noqa: E402
import version_after_event as vae  # noqa: E402
from gemp_version import ids_of, infobox, page_text, ratio  # noqa: E402

GEMP = "https://swccg.com/play/gemp-swccg-server"
WIKI = "https://swccg.com/wiki/api.php"
AGENT = {"User-Agent": "swccg-deck-drafts/1.0"}
SIDES = {"DARK": ("Dark", "DS"), "LIGHT": ("Light", "LS")}
SAME_TEXT = 0.95  # as gemp_version.MATCH
KINDS = ("tournament", "league")
NO_CARD = re.compile(r"\((?:[^()]*\b)?(?:slip|card list|Glossary|Master List|Revised|Starter)\b[^()]*\)$|\(Decipher Errata [^()]*\)$")  # a text, or a mere reprint


class Stop(SystemExit):
    pass


def fetch(url, data=None, gap=1.0):
    for i in range(4):
        time.sleep(gap)
        try:
            return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=AGENT), timeout=90).read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == 3:
                raise
        except (urllib.error.URLError, TimeoutError):
            if i == 3:
                raise
        time.sleep(4 * (i + 1))


# ------------------------------------------------------------------------------------------------ GEMP
class Gemp:
    """GEMP's public answers, from the server or from the folder of an earlier run. Everything received is kept in `keep`."""

    def __init__(self, server, folder=None, keep=None):
        self.server, self.folder, self.keep = server.rstrip("/"), folder and Path(folder), keep and Path(keep)

    def get(self, path, name, optional=False, **query):
        if self.folder:
            f = self.folder / name
            if not f.exists():
                if optional:
                    return None
                raise Stop(f"{f} is missing")
            text = f.read_text(encoding="utf-8")
        else:
            try:
                text = fetch(f"{self.server}/{path}" + ("?" + urllib.parse.urlencode(query) if query else ""))
            except urllib.error.HTTPError as e:
                if optional:
                    return None
                raise Stop(f"GEMP answers {e.code} for {path}: this server may not have \"Find decks\" yet")
        if self.keep:
            (self.keep / name).parent.mkdir(parents=True, exist_ok=True)
            (self.keep / name).write_text(text, encoding="utf-8")
        return text

    def events(self):
        out = []
        for kind in KINDS:
            for c in json.loads(self.get("deck/find", f"events-{kind}.json", kind=kind, list="event")).get("choices") or []:
                out.append((kind, c["value"], c["label"], c["count"]))
        return out

    def decks(self, event):
        """Every public deck of the event: what deck/find says of it, with its cards from deck/found."""
        found, start = {}, 0
        while True:
            a = json.loads(self.get("deck/find", f"find-{start}.json", event=event, **{"from": start}))
            for d in a["decks"]:
                if d["kind"] in KINDS:
                    found[d["id"]] = d
            start += len(a["decks"])
            if not a["decks"] or start >= a["count"]:
                break
        for i, d in found.items():
            x = ET.fromstring(self.get("deck/found", "found/" + re.sub(r"[^\w-]", "_", i) + ".xml", id=i))
            for part, tag in (("main", "card"), ("outside", "cardOutsideDeck")):
                n, titles = collections.Counter(), {}
                for c in x.iter(tag):
                    card = c.get("blueprintId").replace("*", "")    # foil: the same card
                    n[card] += 1
                    titles[card] = c.get("title") or card
                d[part] = n
                d.setdefault("titles", {}).update(titles)
        return list(found.values())

    def standing(self, kind, event):
        """(finished, {player: finish}, {player: record}); finished is None when GEMP does not say."""
        if kind == "tournament":
            t = self.get("tournament/" + urllib.parse.quote(event), "tournament.xml", optional=True)
            if not t:
                return None, {}, {}
            x = ET.fromstring(t)
            return None, {s.get("player"): s.get("standing") for s in x.iter("tournamentStanding") if s.get("standing")}, {}
        t = self.get("lr-event/" + event.removeprefix("lr") + "", "lr-event.json", optional=True, player="all")
        if not t:
            return None, {}, {}
        e = json.loads(t)
        # The place in the table is not the finish: play-off games may follow. So only the record is taken.
        return e.get("status") == "FINISHED", {}, {s["player"]: f"{s['wins']}–{s['losses']}" for s in e.get("standings", [])}


# ------------------------------------------------------------------------------------------------ wiki (read only)
class Wiki:
    def __init__(self, cache=None):
        self.cache = cache and Path(cache)
        self.asked = 0
        self.known = {}

    def api(self, **k):
        k.update(format="json", formatversion=2, action="query")
        body = urllib.parse.urlencode(sorted(k.items()))
        f = self.cache and self.cache / (hashlib.sha1(body.encode()).hexdigest() + ".json")
        if f and f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
        r = json.loads(fetch(WIKI, body.encode()))
        self.asked += 1
        if "error" in r:
            raise Stop("the wiki answers: " + str(r["error"].get("info")))
        if f:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        return r

    def pages(self, titles, content=True):
        """{title as asked: (title it leads to, text or None when there is no such page)}, redirects followed."""
        out = {t: self.known[t, content] for t in titles if (t, content) in self.known}
        titles = sorted(set(titles) - set(out))
        for i in range(0, len(titles), 50):
            part, texts, cont = titles[i:i + 50], {}, {}
            k = dict(prop="revisions", rvprop="content", rvslots="main") if content else dict(prop="info")
            norm_, red, missing = {}, {}, set()
            while True:
                r = self.api(titles="|".join(part), redirects=1, **k, **cont)
                q = r.get("query", {})
                norm_.update({x["from"]: x["to"] for x in q.get("normalized", [])})
                red.update({x["from"]: x["to"] for x in q.get("redirects", [])})
                for p in q.get("pages", []):
                    if p.get("missing") or p.get("invalid"):
                        missing.add(p["title"])
                    elif not content:
                        texts[p["title"]] = ""
                    elif p.get("revisions"):
                        texts[p["title"]] = p["revisions"][0]["slots"]["main"]["content"]
                if "continue" not in r:
                    break
                cont = r["continue"]
            for t in part:
                n = norm_.get(t, t)
                n = red.get(n, n)
                if n not in texts and n not in missing:
                    raise Stop(f"the wiki did not answer for {t}")
                out[t] = self.known[t, content] = (n, texts.get(n))
        return out

    def search(self, words):
        return [x["title"] for x in self.api(list="search", srsearch=words, srwhat="text", srnamespace=0, srlimit=50, srprop="").get("query", {}).get("search", [])]


# ------------------------------------------------------------------------------------------------ cards
def base_id(i):
    """GEMP's id as the wiki's Card: addresses have it: an alternate image (^) is "ai" there."""
    return i.replace("^", "ai")


def shown(title):
    """The printed name as decklists show it: the front of a two-sided card, "(V)" kept, without • and italics."""
    t = re.sub(r"<[^>]+>", "", wiki_parse.strip(title)).replace("•", "").replace("<>", "").replace("''", "")
    t = re.sub(r"\s+", " ", t).strip()
    front = t.split(" / ")[0].strip()
    return front + " (V)" if t.endswith("(V)") and not front.endswith("(V)") else front


class Cards:
    """The cards of the decks last played on one day; what was in force is a question of the day."""

    def __init__(self, wiki, day):
        self.wiki, self.day, self.versions = wiki, day, vae.versions()
        # id -> {page, title, image, type, side, fields}; how it was decided; a later card with another text; an open question
        self.card, self.why, self.passed, self.doubt = {}, {}, {}, {}

    def load(self, ids):
        ids = sorted(ids)
        got = self.wiki.pages(["Card:" + base_id(i) for i in ids])
        target = {i: self.box(got["Card:" + base_id(i)]) for i in ids}
        target = {i: t for i, t in target.items() if t}
        later = {i: self.reprints(p) for i, (p, _) in target.items()}
        text = self.wiki.pages({q for l in later.values() for q in l}) if any(later.values()) else {}
        for i in ids:
            if i not in target:
                self.doubt[i] = "no page: the wiki has no address Card:" + base_id(i)
                continue
            page, box = target[i]
            why = "address"
            if re.fullmatch(r"\d+_\d+", base_id(i)):       # an id that names one text state (1_19o, 1_19d, 1_19ai) is that very version
                verdict = self.versions.check(page, (self.day, self.day))
                if verdict[0] != "ok":
                    self.doubt[i] = f"the version GEMP has now, {page}, may be younger than the deck: {verdict[-1]}"
                for q in later[i]:                          # oldest first: the last one with the same text stays
                    b = self.box(text.get(q))
                    if not b or (ids_of(b[1]) and base_id(i) not in ids_of(b[1])):
                        continue
                    r = ratio(page_text(box), page_text(b[1]))
                    if r is not None and r >= SAME_TEXT:
                        page, box, why = b[0], b[1], f"latest printing of the same text in force ({self.versions.rows[q][7]})"
                    else:
                        self.passed[i] = f"{q} was in force too, but its text is not the one GEMP plays"
            typ = do.canon_type(wiki_parse.plain(box.get("type", "")))
            self.card[i] = dict(page=page, title=shown(box.get("title") or page), image=wiki_parse.plain(box.get("image", "")), type=typ,
                                side=wiki_parse.plain(box.get("side", "")), fields=box)
            self.why[i] = why
            if not typ:
                self.doubt[i] = f"{page} has no card type"

    @staticmethod
    def box(got):
        if not got or not got[1] or not re.search(r"\{\{Card\s*\n", got[1]):
            return None
        return got[0], infobox(got[1])

    def reprints(self, page):
        """Later versions of the same card, side, type and line that were in force on the day of the event, oldest first."""
        rows, r = self.versions.rows, self.versions.rows.get(page)
        if not r or not r[4]:
            return []
        out = []
        for q in self.versions.fam.get(r[3], []):
            s = rows[q]
            if (q != page and vae.norm_title(s[0]) == vae.norm_title(r[0]) and s[1:3] == r[1:3] and s[8] == r[8] and not vae.VARIANT_RX.search(q) and not NO_CARD.search(q)
                    and s[5] and r[5] < s[5] <= self.day):
                out.append((s[5], q))
        return [q for _, q in sorted(out)]

    def line(self, i, count, gemp_title):
        c = self.card.get(i)
        if not c:
            return do.card_line(count, re.sub(r"[\[\]{}|]", "", gemp_title))
        label = "" if c["title"] == c["page"] else "|label=" + c["title"]
        if c["image"]:
            return do.card_line(count, "{{CardLink|%s|%s%s}}" % (c["page"], c["image"], label))
        return do.card_line(count, "[[%s%s]]" % (c["page"], "" if not label else "|" + c["title"]))


# ------------------------------------------------------------------------------------------------ players
def handle_pages(handle, title, text):
    """The pages that this page says belong to a GEMP handle: "'''Name''' (GEMP handle '''x''')" on a player's own page, and the
    column "GEMP handle" of a roster."""
    out, h = set(), re.escape(handle)
    # a player's own page: "'''Name''' (GEMP handle '''x''' ..." in the line that begins with the name the page is about
    lead = next((l for l in text.split("\n") if l.startswith("'''") and not l.startswith("''''")), "")
    for m in re.finditer(r"\bGEMP (?:handle|name|username)s?:? ((?:'''[^'\n]+'''(?:, and |, | and | / | or )?)+)", lead):
        if re.search(r"'''\s*" + h + r"\s*'''", m[1], re.I):
            out.add(title)
    head = None
    for l in text.split("\n"):
        if l.startswith("{|"):
            head = None
        elif l.startswith("!"):
            head = [wiki_parse.plain(x) for x in re.split(r"!!|\|\|", l[1:])]
        elif head and l.startswith("| ") and "||" in l:
            cells = [x.strip() for x in l[1:].split("||")]
            for n, name in enumerate(head):
                if re.fullmatch(r"GEMP (?:handle|name|username)", name, re.I) and n < len(cells) and wiki_parse.plain(cells[n]).lower() == handle.lower():
                    who = [k for k, x in enumerate(head) if x == "Player"]
                    link = wiki_parse.links(cells[who[0]]) if who and who[0] < len(cells) else []
                    if len(link) == 1:
                        out.add(link[0][0])
    return out


def find_players(wiki, handles, given):
    """({GEMP name: page}, {GEMP name: how it was decided})"""
    page, why = {}, {}
    if given:
        got = wiki.pages(given.values(), content=False)
        for h, p in given.items():
            if got[p][1] is None:
                raise Stop(f"--players: the wiki has no page {p}")
            page[h], why[h] = got[p][0], "given with --players"
    hits = {h: wiki.search('"GEMP handle" "%s"' % h.replace('"', "")) for h in sorted(handles) if h not in page}
    texts = wiki.pages({t for l in hits.values() for t in l}) if any(hits.values()) else {}
    said = {h: {p: t for t in l for p in handle_pages(h, *texts[t]) if texts[t][1]} for h, l in ((h, [t for t in l if texts[t][1]]) for h, l in hits.items())}
    real = wiki.pages({p for s in said.values() for p in s}, content=False) if any(said.values()) else {}
    for h, s in said.items():
        named = {real[p][0]: t for p, t in s.items() if real[p][1] is not None}
        if len(named) == 1:
            (page[h], where), = named.items()
            why[h] = f"the wiki says so on {where}"
        elif named:
            why[h] = "OPEN: the wiki gives this handle to " + " and ".join(sorted(named))
        else:
            why[h] = "OPEN: no page of the wiki says whose handle this is"
    return page, why


# ------------------------------------------------------------------------------------------------ pages
def clean_title(t):
    """As MediaWiki stores a title: no characters it refuses, underscores are spaces."""
    t = re.sub(r"\s+", " ", re.sub(r"[#<>\[\]{}|\x00-\x1f]", "", t).replace("_", " ")).strip()
    return t[:1].upper() + t[1:]


def objective(deck, cards):
    o = [i for i in deck["main"] if (cards.card.get(i) or {}).get("type") == "Objective"]
    return cards.card[o[0]] if len(o) == 1 else None


def link(page, label):
    return f"[[{page}]]" if page == label else f"[[{page}|{label}]]"


def render(deck, cards, event, others, year):
    side = SIDES[deck["side"]][0]
    info = [("Player", link(deck["who"], deck["who"]) if deck["linked"] else deck["who"]), ("Event", event["link"]), ("Format", event["formats"][deck["format"]]),
            ("Side", f"[[{side} Side|{side}]]")]
    o = objective(deck, cards)
    if o:
        info.append(("Starting Card", cards.line(next(i for i in deck["main"] if cards.card.get(i) is o), 1, "")[len("* 1x "):]))
    groups = collections.defaultdict(list)
    order = lambda i: ((cards.card.get(i) or {}).get("title") or deck["titles"][i]).lower()
    for i in sorted(deck["main"], key=order):
        groups[(cards.card.get(i) or {}).get("type") or "Not identified"].append(cards.line(i, deck["main"][i], deck["titles"][i]))
    blocks = ["\n".join([f"'''{t}'''"] + groups[t]) for t in sorted(groups, key=do.heading_order_key)]
    left, right = do.balance_columns("\n\n".join(blocks), "")
    out = ["== Deck info =="] + [f"* '''{k}:''' {v}" for k, v in info] + ["", "== Decklist ==", "", '{| class="wikitable" style="width:100%;"', "|-",
           '| style="width:50%; vertical-align:top;" |', left, '| style="width:50%; vertical-align:top;" |', right, "|}"]
    if deck["outside"]:
        names = [cards.card[i]["title"] if i in cards.card else deck["titles"][i] for i in deck["main"]]
        ctx = do.DeckContext(date=cards.day, side=side, deck_names=names, source="gemp")
        entries = []
        for i in sorted(deck["outside"], key=order):
            c = cards.card.get(i) or {}
            where = do.classify(c.get("title") or deck["titles"][i], c.get("type"), c.get("type") == "Defensive Shield", ctx, do.GROUP_OUTSIDE)
            entries.append(do.OutsideEntry(cards.line(i, deck["outside"][i], deck["titles"][i]), where.where, where.sublabel))
        out += [""] + do.render_outside_block(entries, deck_names=names + [cards.card[i]["page"] for i in deck["main"] if i in cards.card])
    out += ["", "== See also ==", "* " + event["link"]] + [f"* [[{t}]]" for t in others]
    out += ["", "== Sources ==", f"* [{deck['address']} Deck on GEMP], made public there after the event.", "", "", "[[Category:Decklists]]",
            f"[[Category:{side} Side decks]]", f"[[Category:{year}]]"]
    return "\n".join(out) + "\n"


def back(text, deck, cards):
    """Reads the draft with the wiki's own parse.py and compares it with the deck, card by card. [] when both are the same."""
    p = wiki_parse.parse(dict(page="draft", revid=0, text=text))
    bad = []
    for part in ("main", "outside"):
        want, got = collections.Counter(), collections.Counter()
        for i, n in deck[part].items():
            c = cards.card.get(i)
            page = c and wiki_parse.title(c["page"])
            want[(None, wiki_parse.plain(deck["titles"][i])) if not c else (page, c["type"] or "Not identified") if part == "main" else page] += n
        for page, n, group, label in p[part]:
            got[((page, group) if part == "main" else page) if page else (None, label)] += n
        bad += [f"{part}: {k} is {got[k]} on the page and {want[k]} in the deck" for k in sorted(set(want) | set(got), key=str) if want[k] != got[k]]
        if sum(got.values()) != sum(deck[part].values()):
            bad.append(f"{part}: {sum(got.values())} cards on the page, {sum(deck[part].values())} in the deck")
    bad += [f"parse.py: {x}" for x in p["bad"] + p["notes"]]
    return bad


def converter(gemp, linked):
    """{(id, page): id the wiki's converter gives for the linked page, when that is another card}: the check in the other direction."""
    os.environ["GEMP_FORK"] = gemp
    import gemp_map
    import gemp_version as gv
    gemp_map.FORK = Path(gemp)
    bare = lambda i: gemp_map.alias_target(i) or i
    out = {}
    for (i, _), c in linked.items():
        p = gv.pick(c["page"], c["fields"], c["side"], None)
        if p.card_id is None or bare(p.card_id) != bare(re.sub(r"ai$", "", base_id(i))):
            out[i, c["page"]] = p.card_id
    return out


# ------------------------------------------------------------------------------------------------ the run
def same_list(d):
    return d["player"], d["side"], tuple(sorted(d["main"].items())), tuple(sorted(d["outside"].items()))


def run(a):
    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        raise Stop(f"{out} is not empty")
    wiki, gemp = Wiki(a.cache), Gemp(a.server, a.source, out / "source")
    known = {e: (k, label) for k, e, label, _ in gemp.events()}
    if a.event not in known:
        raise Stop(f"GEMP has no public decks of an event {a.event}. The events it has: --list")
    kind, name = known[a.event]
    decks = gemp.decks(a.event)
    done, finish, record = gemp.standing(kind, a.event)
    if done is False:
        raise Stop(f"{name} is not finished in GEMP. Its players still play with these decks: come back when it is.")
    ask, notes = [], []                              # open questions of the event, plain facts
    if kind == "league" and done is None:
        ask.append("GEMP did not say whether this league is finished. Check that before anything is published.")
    left = [d for d in decks if d["side"] not in SIDES]
    if left:
        ask.append("Left out, GEMP gives no side: " + ", ".join(d["id"] for d in left))
    # the same list again (another order of the cards) is one page; the first game counts
    once = {}
    for d in sorted((d for d in decks if d["side"] in SIDES), key=lambda d: (d["time"] or 0, d["id"])):
        if same_list(d) in once:
            notes.append(f"{d['id']} is the same list as {once[same_list(d)]['id']}")
        else:
            once[same_list(d)] = d
    decks = list(once.values())
    if not decks:
        raise Stop("no decks")
    if any(not d["time"] for d in decks):
        raise Stop("GEMP gives no date for some decks; the versions in force can't be told")
    day_of = lambda ms: datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d")
    for d in decks:
        d["day"] = day_of(d["time"])
    first, last = min(d["day"] for d in decks), max(d["day"] for d in decks)

    # the event page and the formats
    title = clean_title(a.page or name)
    formats = {d["format"] for d in decks}
    got = wiki.pages([title])[title]
    event_text = got[1]
    if event_text is None:
        ask.append(f"The wiki has no page \"{title}\" for the event. Give its title with --page, or make the page first.")
    else:
        title = got[0]
    event = dict(link=f"[[{title}]]", formats={})
    meant = {d["name"]: d.get("wiki") or d["name"] for d in gemp_formats()}
    pages = {f: meant.get(f, f) for f in formats if f}
    cats = {}
    if pages:
        for p in wiki.api(titles="|".join(sorted(set(pages.values()))), prop="categories", clcategories="Category:Formats", cllimit="max")["query"]["pages"]:
            cats[p["title"]] = bool(p.get("categories"))
    for f in formats:
        if f and cats.get(pages[f]):
            event["formats"][f] = link(pages[f], pages[f])
        else:
            event["formats"][f] = f or "—"
            ask.append(f"Format {f or 'unknown'}: the wiki has no page of a format with that title, so it is not linked.")

    # players and cards
    given = {}
    if a.players:
        for l in open(a.players, encoding="utf-8"):
            if l.strip() and not l.startswith("#"):
                h, p = l.rstrip("\n").split("\t")[:2]
                given[h.strip()] = p.strip()
    who, how = find_players(wiki, {d["player"] for d in decks}, {h: p for h, p in given.items() if h in {d["player"] for d in decks}})
    days = {}
    for day in sorted({d["day"] for d in decks}, reverse=True):     # the last day first, with all cards: the others then need no more pages
        days[day] = Cards(wiki, day)
        days[day].load({i for d in decks if day in (last, d["day"]) for part in ("main", "outside") for i in d[part]})
    year = (re.match(r"(?:19|20)\d\d\b", title) or [last[:4]])[0]

    # titles
    prefix, taken = clean_title(a.prefix or title), collections.Counter()
    site = re.sub(r"/gemp-swccg-server$", "/gemp-swccg", a.server.rstrip("/"))
    for d in decks:
        d["ask"], cards = [], days[d["day"]]
        d["linked"] = d["player"] in who
        d["who"] = who.get(d["player"], d["player"])
        if not d["linked"]:
            d["ask"].append(f"player {d['player']}: " + how[d["player"]].removeprefix("OPEN: "))
        o = objective(d, cards)
        if o:
            label = o["title"]
        else:
            label = d["name"]
            d["ask"].append("no Objective: GEMP does not say what the deck started with, so there is no Starting Card line and the title has the player's own name for the deck")
        d["title"] = clean_title(f"{prefix} {re.sub(r' [(][^()]*[)]$', '', d['who'])} {SIDES[d['side']][1]} {label}")
        taken[d["title"].lower()] += 1
        if taken[d["title"].lower()] > 1:           # as the wiki does: "... Hidden Base (2)", in the order they were played
            d["title"] += f" ({taken[d['title'].lower()]})"
        d["address"] = f"{site}/decks.html?" + urllib.parse.urlencode(dict(event=a.event, player=d["player"], side=d["side"]))
        if len(d["title"].encode()) > 255:
            d["ask"].append("the title is too long for the wiki")
        if sum(d["main"].values()) != 60:
            d["ask"].append(f"{sum(d['main'].values())} cards in the deck, not 60")
        for i in list(d["main"]) + list(d["outside"]):
            if i in cards.doubt:
                d["ask"].append(f"card {d['titles'][i]} ({i}): {cards.doubt[i]}")
            c = cards.card.get(i)
            if c and c["side"] in ("Dark", "Light") and c["side"] != SIDES[d["side"]][0]:
                d["ask"].append(f"card {c['page']} ({i}) is a card of the other side")
    live = wiki.pages([d["title"] for d in decks], content=False)
    old = [p for p, *_ in wiki_parse.links(event_text or "") if re.search(r" (?:DS|LS) ", p)]
    for d in decks:
        if live[d["title"]][1] is not None:
            d["ask"].append("a page with this title exists already" + ("" if live[d["title"]][0] == clean_title(d["title"]) else f" and leads to {live[d['title']][0]}"))
        near = [p for p in old if f" {d['who']} {SIDES[d['side']][1]} ".lower() in p.lower() and p != d["title"]]
        if near:
            d["ask"].append("the event page links a list of this player and side already, perhaps this deck: " + ", ".join(near))

    # the texts
    names, drafts = set(), []
    for d in decks:
        others = [x["title"] for x in decks if x["player"] == d["player"] and x is not d]
        d["text"] = render(d, days[d["day"]], event, others, year)
        d["bad"] = back(d["text"], d, days[d["day"]])
        d["ask"] += ["READ BACK WRONG: " + b for b in d["bad"]]
        f = re.sub(r"[^\w()'.,&!-]", "_", d["title"])
        while f.lower() in names:
            f += "_"
        names.add(f.lower())
        d["file"] = f"pages/{f}.wiki"
    linked = {(i, days[d["day"]].card[i]["page"]): days[d["day"]].card[i] for d in decks for part in ("main", "outside") for i in d[part] if i in days[d["day"]].card}
    other = converter(a.gemp, linked) if a.gemp else None
    for d in decks:
        d["ask"] += [f"card {page}: the wiki's converter makes {n or 'no card'} of this page, the deck has {i}" for (i, page), n in (other or {}).items()
                     if (i in d["main"] or i in d["outside"]) and days[d["day"]].card[i]["page"] == page]
    (out / "pages").mkdir(parents=True, exist_ok=True)
    for d in decks:
        (out / d["file"]).write_text(d["text"], encoding="utf-8")
    ready = [d for d in decks if not d["ask"] and not ask]
    (out / "batch.tsv").write_text("".join(f"{d['title']}\t{d['file']}\n" for d in ready), encoding="utf-8")
    (out / "base_revids.json").write_text(json.dumps({d["title"]: 0 for d in ready}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "event-table.wiki").write_text(table(decks, finish, record), encoding="utf-8")
    (out / "report.md").write_text(report(name, a, title, first, last, decks, ready, ask, notes, how, days, linked, other, finish), encoding="utf-8")
    print(f"{len(decks)} drafts in {out}, {len(ready)} without an open question. Read back wrong: {sum(bool(d['bad']) for d in decks)}. Requests to the wiki: {wiki.asked}. Now read {out}/report.md")
    return decks


def gemp_formats():
    import gemp_importable as gi
    return json.loads(gi.FORMATS_JSON.read_text(encoding="utf-8"))


def table(decks, finish, record):
    """Finish, Player, Dark, Light, as on the pages of the GEMPC. A finish is only there when GEMP has one."""
    by = collections.OrderedDict()
    for d in decks:
        by.setdefault(d["player"], []).append(d)
    place = lambda h: int(finish[h]) if str(finish.get(h, "")).isdigit() else 10 ** 6
    head = ["Finish"] * bool(finish) + ["Player"] + ["Record"] * bool(record) + ["Dark", "Light"]
    rows = ['{| class="wikitable sortable"', "|-", "! " + " !! ".join(head)]
    for h in sorted(by, key=lambda h: (place(h), by[h][0]["who"].lower())):
        d = by[h][0]
        cell = [str(finish.get(h) or "—")] if finish else []
        cell.append(f"[[{d['who']}]]" if d["linked"] else d["who"])
        cell += [record.get(h, "—")] if record else []
        for side in ("DARK", "LIGHT"):
            cell.append("<br/>".join(f"[[{x['title']}|{x['title'].split(' ' + SIDES[side][1] + ' ', 1)[1]}]]" for x in by[h] if x["side"] == side) or "—")
        rows += ["|-", "| " + " || ".join(cell)]
    return "\n".join(rows + ["|}"]) + "\n"


def report(name, a, title, first, last, decks, ready, ask, notes, how, days, linked, other, finish):
    o = [f"# {name} ({a.event})", "", f"Event page: {title}. Decks last played {first} to {last}. {len(decks)} drafts, {len(ready)} without an open question (batch.tsv).",
         "Nothing was published.", "", "## The event", ""]
    o += [f"- {x}" for x in ask] or ["- no open question"]
    if not finish:
        o.append("- GEMP gives no final places here, so the table has no column Finish.")
    o += [f"- {x}" for x in notes]
    o += ["", "## Pages with an open question", ""]
    for d in decks:
        if d["ask"]:
            o += [f"### {d['title']}", "", f"{d['file']}, deck {d['id']} \"{d['name']}\"", ""] + [f"- {x}" for x in dict.fromkeys(d["ask"])] + [""]
    if all(not d["ask"] for d in decks):
        o += ["none", ""]
    o += ["## Players", "", "| GEMP | Wiki page | Why |", "|---|---|---|"]
    o += [f"| {h} | {next(d['who'] for d in decks if d['player'] == h) if not w.startswith('OPEN') else '**?**'} | {w} |" for h, w in sorted(how.items())]
    o += ["", "## Card versions that are not simply the address of the id", "", "| GEMP | Page | Why |", "|---|---|---|"]
    why = {(i, c.card[i]["page"], w) for c in days.values() for i, w in c.why.items() if w != "address"}
    o += [f"| {i} | {page} | {w} |" for i, page, w in sorted(why)]
    passed = {(i, c.card[i]["page"], w) for c in days.values() for i, w in c.passed.items()}
    o += ["", "## Later cards that were not linked", ""] + ([f"- {i} {page}: {w}" for i, page, w in sorted(passed)] or ["none"])
    o += ["", "## Read back", "", f"parse.py of the wiki read every draft again: {sum(not d['bad'] for d in decks)} of {len(decks)} have the cards, headings and counts of the deck "
          f"({sum(sum(d['main'].values()) + sum(d['outside'].values()) for d in decks)} cards)."]
    o.append("Page back to card id with gemp_version.py: " + ("not run (--gemp)" if other is None else f"{len(linked) - len(other)} of {len(linked)} cards give the id of the deck."))
    return "\n".join(o) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list", action="store_true")
    p.add_argument("--event", metavar="ID")
    for x in ("page", "prefix", "players", "gemp", "cache", "out"):
        p.add_argument("--" + x)
    p.add_argument("--from", dest="source")
    p.add_argument("--server", default=GEMP)
    a = p.parse_args()
    if a.list:
        for kind, i, label, n in Gemp(a.server, a.source).events():
            print(f"{i}\t{kind}\t{n} decks\t{label}")
    elif a.event and a.out:
        run(a)
    else:
        p.error("--list, or --event and --out")


if __name__ == "__main__":
    main()
