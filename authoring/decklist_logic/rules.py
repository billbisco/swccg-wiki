"""Logic rules for transcribed decklists (swccg-guild/work#1545).

Each rule looks at one deck (parse.Deck) with card data and returns Flag objects. Every flag quotes the card text
(or card field) it relies on, so a person re-checking it against the scan can see why it fired.

Rules
  REQ-DEPLOY      a Weapon / Device (or an Effect that deploys on "your ...") needs a card the deck does not have:
                  "Deploy on your AAT" with no AAT in the deck (the Open Fire! example, 8 Dec 2026).
  REQ-OBJECTIVE   "Deploy on your [Reflections 2] objective" / objective-title targets with another objective.
  OTHER-SIDE      the line links a card of the other side (fixes belong to #1501; listed for the scan check).
  NOT-IN-POOL     no card of that game title is in the event's pool (Original VSn / Virtual Block X.Y / Decipher).
  CARD-AFTER-EVENT  every printing of the card is dated after the event (it did not exist yet).
  VERSION-AFTER-EVENT  the linked version is dated after the event but an earlier one exists (link fix, owned by
                  #1544b / #1529b; reported, not sharded).
  OBJECTIVE-COUNT more than one Objective in the deck.
  DUP-LOCATION    two or more copies of one unique (•) location in the deck (a second copy can never deploy).
  DUP-SHIELD      the same Defensive Shield listed twice outside the deck.
  NO-SUCH-CARD    the line names no card of that game title (red link / plain text), with the nearest titles.
  NEAR-MISS       a card that (almost) no other transcribed deck plays, whose title looks like a common card's
                  (a sheet nickname read as the wrong card, e.g. "Naval Valor" for "Nevar Yalnal").
"""
import difflib
import re
from dataclasses import dataclass

DECK_TYPES_WITH_BODIES = ("Character", "Starship", "Vehicle", "Creature")


@dataclass
class Flag:
    page: str
    lineno: int
    rule: str
    reason: str
    shown: str = ""
    dest: str = ""
    sharded: bool = True

    def row(self):
        return [self.page, str(self.lineno), self.rule, self.reason]


def unwiki(s: str) -> str:
    s = (s or "").replace("{{!}}", "|")
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"'''?|<[^>]+>", "", s)
    return s.replace("’", "'").replace("&lt;", "<").replace("&gt;", ">").strip()


def norm_title(s: str) -> str:
    s = unwiki(s).replace("•", "").replace("<>", "").replace("’", "'")
    s = re.sub(r"[^\w' ()-]", "", s)
    return re.sub(r"\s+", " ", s).strip().casefold()


def base_title(s: str) -> str:
    """Game title without page qualifiers; keeps (V)."""
    s = unwiki(s)
    v = " (V)" if re.search(r"\(V\)", s) else ""
    s = re.sub(r"\s*\([^()]*\)", "", s).strip()
    return s + v


# --------------------------------------------------------------------------------------------------------------
# Card data view

class CardData:
    """Card facts for one deck line: the linked wiki page's infobox, enriched with scomp data of the same title."""

    def __init__(self, wiki: dict | None, scomp: dict | None):
        self.w = wiki or {}
        self.s = (scomp or {}).get("front", {}) if scomp else {}

    @property
    def type(self):
        return self.w.get("type") or self.s.get("type") or ""

    @property
    def side(self):
        return self.w.get("side") or ""

    @property
    def title(self):
        return unwiki(self.w.get("title") or self.s.get("title", "")).replace("•", "").strip()

    @property
    def game_text(self):
        return unwiki(self.w.get("game_text") or self.s.get("gametext") or "")

    def hay(self) -> str:
        """Everything that names what the card is: title, subtype, lore, icons, characteristics."""
        parts = [self.w.get("title", ""), self.w.get("display_title", ""), self.w.get("subtype", ""),
                 self.w.get("lore", ""), self.w.get("icons", ""), self.w.get("characteristics", ""),
                 self.s.get("title", ""), self.s.get("subType", ""), self.s.get("lore", ""),
                 " ".join(self.s.get("icons", []) or []), " ".join(self.s.get("characteristics", []) or []),
                 " ".join(self.s.get("extraText", []) or [])]
        return unwiki(" | ".join(p for p in parts if p))

    @property
    def subtype(self):
        return unwiki(self.s.get("subType") or self.w.get("subtype") or "")

    @property
    def unique(self):
        u = (self.w.get("uniqueness") or "")
        return u.lower().startswith("unique") or (self.s.get("uniqueness") == "*")


# --------------------------------------------------------------------------------------------------------------
# Requirement vocabulary: what "Deploy on your X" can mean, and how to find X in a deck.

def _word(term, flags=re.I):
    return re.compile(r"(?<![\w-])" + re.escape(term) + r"s?(?![\w-])", flags)


def _cls(pred):
    return pred


CLASS_TERMS = {
    # term: predicate(CardData) -> bool
    "character": lambda c: c.type == "Character",
    "warrior": lambda c: c.type == "Character" and _word("warrior").search(c.hay()) is not None,
    "pilot": lambda c: c.type == "Character" and _word("pilot").search(c.hay()) is not None,
    "capital starship": lambda c: c.type == "Starship" and c.subtype.lower().startswith("capital"),
    "starfighter": lambda c: c.type == "Starship" and c.subtype.lower().startswith("starfighter"),
    "droid starfighter": lambda c: c.type == "Starship" and "droid" in c.hay().lower(),
    "starship": lambda c: c.type == "Starship",
    "vehicle": lambda c: c.type == "Vehicle",
    "droid": lambda c: c.type == "Character" and ("droid" in c.subtype.lower() or _word("droid").search(c.hay()) is not None),
    "battle droid": lambda c: c.type == "Character" and _word("battle droid").search(c.hay()) is not None,
    "astromech droid": lambda c: c.type == "Character" and "astromech" in c.hay().lower(),
    "alien": lambda c: c.type == "Character" and "alien" in c.subtype.lower(),
    "Rebel": lambda c: c.type == "Character" and _word("Rebel", 0).search(c.hay()) is not None,
    "Imperial": lambda c: c.type == "Character" and _word("Imperial", 0).search(c.hay()) is not None,
    "Jedi": lambda c: c.type == "Character" and _word("Jedi", 0).search(c.hay()) is not None,
}
# plain words looked up in title / subtype / lore / icons / characteristics of characters, starships, vehicles
HAY_TERMS = ["AAT", "AT-ST", "AT-AT", "A-wing", "B-wing", "X-wing", "Y-wing", "TIE Avenger", "TIE Bomber", "TIE",
             "T-47", "STAP", "Fambaa", "Star Destroyer", "Sandcrawler", "Blockade Flagship", "Big One", "Hutt",
             "Wookiee", "Gungan", "smuggler", "bounty hunter", "assassin", "scout", "biker scout", "spy", "gambler",
             "Royal Guard", "Rebel Agent", "bomber", "apprentice", "admiral", "general", "commander", "captain",
             "gangster", "thief", "Undercover spy", "Lars", "Fett"]
FACTION_RX = re.compile(r"(Imperial|Rebel|Republic|First Order|Resistance|Separatist|Trade Federation)\s+(.+)")
LOCATION_WORDS = re.compile(r"(?i)\b(site|system|sector|docking bay|table|location|battleground|war room|throne room|"
                            r"farm|prison|pit|desert|junkyard|marker|interior|exterior|cantina|bunker|chamber|"
                            r"hut|senate|kachirho|rendezvous point|back door|swamp|forest|cave|weapon|effect|"
                            r"objective|opponent|captured|just|lost|captive|marker)\b")
# persona names as printed in game text -> names to look for in deck card titles
PERSONA = {
    "Vader": ["Vader"], "Sidious": ["Sidious", "Palpatine"], "Emperor": ["Emperor", "Palpatine", "Sidious"],
    "Luke": ["Luke"], "Han": ["Han"], "Leia": ["Leia"], "Chewie": ["Chewie", "Chewbacca"],
    "Obi-Wan": ["Obi-Wan", "Obi", "Kenobi"], "Yoda": ["Yoda"], "Maul": ["Maul"], "Mace": ["Mace"], "Skywalker": ["Skywalker", "Luke", "Anakin"],
    "Qui-Gon": ["Qui-Gon"], "Anakin": ["Anakin"], "Amidala": ["Amidala", "Padmé", "Padme"], "Galen": ["Galen"],
    "Boba Fett": ["Boba Fett"], "Jabba": ["Jabba"], "Kylo": ["Kylo", "Ben Solo"], "Grievous": ["Grievous"],
    "Dooku": ["Dooku"], "Aayla": ["Aayla"], "Panaka": ["Panaka"], "Aurra Sing": ["Aurra Sing"],
    "IG-88": ["IG-88"], "Zuckuss": ["Zuckuss"], "Mara Jade": ["Mara Jade"], "Kyle Katarn": ["Kyle Katarn"],
    "Cyborg Commander": ["Cyborg Commander"], "Chief Bast": ["Chief Bast"], "C-3PO": ["C-3PO", "3PO", "See-Threepio", "Threepio"],
    "R2-D2": ["R2-D2", "Artoo"], "Lando": ["Lando"], "Feltipern Trevagg": ["Feltipern Trevagg"],
    "Falcon": ["Falcon"], "Xizor": ["Xizor"], "Guri": ["Guri"], "Tarkin": ["Tarkin"],
}

DEPLOY_RX = re.compile(r"\bDeploy (only )?on (your |any |a |an |one of your )?([^.;:]+)")
CUT_RX = re.compile(r"\s+(?:to|if|at|for|and may|and is|and cross|just|present|with|even|when|while|unless|"
                    r"\(|immediately|instead|that)\b.*$|\s*\(.*$")


def requirement_terms(text: str):
    """Yield (quote, owner_word, [alternatives]) for each 'Deploy on ...' clause."""
    for m in DEPLOY_RX.finditer(text):
        target = CUT_RX.sub("", m.group(3)).strip()
        alts = [a.strip() for a in re.split(r",\s*|\s+or\s+|\s+and/or\s+", target) if a.strip()]
        yield m.group(0)[:160], (m.group(2) or "").strip(), alts


def _clean_alt(a: str) -> str:
    a = re.sub(r"^(your|any|a|an|one of your|opponent's)\s+", "", a.strip())
    a = re.sub(r"\[[^\]]*\]\s*", "", a)            # icons like [Episode I]
    a = re.sub(r"\bnon-\S+\s*", "", a)
    a = re.sub(r"\s+of ability.*$", "", a)
    a = re.sub(r"'+", "", a).strip()
    return a


def alt_matcher(alt: str, deck_side: str, universe=None):
    """-> (kind, label, predicate) or None when the alternative is not a deck-checkable requirement."""
    a = _clean_alt(alt)
    if not a or LOCATION_WORDS.search(a):
        return None
    low = a.lower().rstrip("s") if a.lower() not in ("rebel scouts",) else a.lower()
    for term in sorted(CLASS_TERMS, key=len, reverse=True):
        if low == term.lower() or low == term.lower() + "s" or a.lower() == term.lower() + "s":
            return ("class", term, CLASS_TERMS[term])
    m = FACTION_RX.fullmatch(a)
    if m:                                     # "Imperial warrior" = an Imperial that is a warrior
        sub = alt_matcher(m.group(2), deck_side, universe)
        frx = _word(m.group(1), 0)
        if sub:
            return ("both", a, lambda c, frx=frx, p=sub[2]: p(c) and frx.search(c.hay()) is not None)
        return None
    for term in sorted(HAY_TERMS, key=len, reverse=True):
        if re.fullmatch(re.escape(term) + r"s?", a, re.I):
            rx = _word(term, re.I)
            return ("word", term, lambda c, rx=rx: c.type in DECK_TYPES_WITH_BODIES and rx.search(c.hay()) is not None)
    for name, looks in PERSONA.items():
        if a == name or a.startswith(name + " ("):
            if universe is not None and not universe.persona_on_side(looks, deck_side):
                return None                               # the other side's persona: opponent may supply it
            rxs = [re.compile(r"(?<![\w-])" + re.escape(x) + r"(?![\w-])") for x in looks]
            return ("persona", name,
                    lambda c, rxs=rxs: any(r.search(c.title) or r.search(unwiki(c.w.get("display_title", ""))) for r in rxs))
    return None


def deck_cards(deck, cards):
    """[(line, CardData)] for every deck and outside line with card data."""
    return [(l, cards(l)) for l in deck.lines]


TREATED_AS_RX = re.compile(r"[“\"]([^”\"]+)[”\"][^.]*?\bmay be treated as\b")


def treated_as_terms(allc) -> set:
    """Terms another deck card lets stand in for its own kind: AT-RT (Virtual Block 9): '"T-47" on [Hoth] weapons may be
    treated as "AT-RT"', so Dual Laser Cannon (V) ("Deploy on your T-47") is fine in an AT-RT deck (work#1545,
    8 Dec 2026: 8 Republic At War decks of 2014)."""
    return {m.group(1).strip().lower() for c in allc for m in TREATED_AS_RX.finditer(c.game_text)}


def _squash(s: str) -> str:
    return re.sub(r"(.)\1+", r"\1", unwiki(s).lower())


def deploy_named_by_other(cd, allc) -> bool:
    """Another deck card names this one as going on it: AT-RT (PC Errata 2014 card) "Dual Laser Cannnon may deploy
    aboard" / "may [download] Dual Laser Cannon aboard" (typos like 'Cannnon' are squashed)."""
    name = re.sub(r"\s*\(V\)", "", base_title(cd.title)).strip()
    if len(name) < 4:
        return False
    k = re.escape(_squash(name))
    rx = re.compile(k + r"[^.]*\bmay (?:deploy|be deployed)\b|\bmay (?:▼|download|deploy) [^.]*" + k)
    return any(rx.search(_squash(o.game_text)) for o in allc if o is not cd)


def rule_requirements(deck, view, universe=None):
    """REQ-DEPLOY: Weapons / Devices name the card they deploy on; Effects that deploy on 'your ...' too."""
    out = []
    allc = [cd for _, cd in view if cd is not None]
    aliased = treated_as_terms(allc)
    # lines with no card data (plain text, red links, "unconfirmed" readings) might be the card that is needed:
    # they count as a match when their shown text names it
    loose = [unwiki(l.shown) for l, cd in view if cd is None and l.shown]
    for l, cd in view:
        if l.part != "deck" or cd is None or cd.type not in ("Weapon", "Device", "Effect", "Utinni Effect"):
            continue
        if cd.side and deck.side and cd.side != deck.side:
            continue
        text = cd.game_text
        if deploy_named_by_other(cd, allc):
            continue
        for quote, owner, alts in requirement_terms(text):
            if re.search(r"(?i)or use \d+ Force to deploy|\bor\b[^.]*\bdeploy on\b", text[text.find(quote):][:200]):
                continue                                  # another way to deploy it
            if cd.type in ("Effect", "Utinni Effect") and owner not in ("your", "one of your", ""):
                continue
            if cd.type == "Device" and owner == "any":
                continue                                  # e.g. Restraining Bolt goes on opponent's droids
            ms = [alt_matcher(a, deck.side, universe) for a in alts]
            if not ms or any(m is None for m in ms):
                continue                                  # some alternative is not checkable: no flag
            if cd.type in ("Effect", "Utinni Effect") and owner == "" and any(m[0] != "persona" for m in ms):
                continue
            if any(any(m[2](c) for c in allc if c is not cd) for m in ms):
                continue
            if any(m[1].lower() in aliased for m in ms):
                continue                                  # another deck card lets its own kind count as this one
            if loose and any(re.search(r"(?i)(?<![\w-])" + re.escape(m[1].split()[-1]), t) for t in loose for m in ms):
                continue
            if loose and any(m[0] == "persona" and any(re.search(r"(?<![\w-])" + re.escape(x), t)
                                                       for x in PERSONA[m[1]] for t in loose) for m in ms):
                continue
            need = " or ".join(m[1] for m in ms)
            out.append(Flag(deck.title, l.lineno, "REQ-DEPLOY",
                            f"{l.shown}: card text \"{quote.strip()}\" but the deck has no {need}",
                            l.shown, l.dest))
            break
    return out


def rule_objective(deck, view):
    out = []
    objs = [(l, cd) for l, cd in view if l.part == "deck" and cd is not None and cd.type == "Objective"]
    n = sum(l.qty for l, _ in objs)
    if n > 1:
        l = objs[1][0] if len(objs) > 1 else objs[0][0]
        names = "; ".join(f"{x.qty}x {x.shown}" for x, _ in objs)
        out.append(Flag(deck.title, l.lineno, "OBJECTIVE-COUNT",
                        f"{n} Objectives in the deck ({names}); a deck may include only one Objective", l.shown, l.dest))
    obj_text = " ".join(cd.title + " " + unwiki(cd.w.get("set", "")) + " " + unwiki(cd.w.get("icons", ""))
                        + " " + " ".join(cd.s.get("icons", []) or []) for _, cd in objs)
    for l, cd in view:
        if l.part != "deck" or cd is None or cd.type == "Objective":
            continue
        m = re.search(r"Deploy on your \[([^\]]+)\] objective", cd.game_text)
        if m and objs and all(cd2.w.get("set") for _, cd2 in objs):
            icon = m.group(1).replace("Reflections 2", "Reflections II").replace("Reflections2", "Reflections II")
            if icon.lower() not in obj_text.lower() and icon.replace(" II", " 2").lower() not in obj_text.lower():
                out.append(Flag(deck.title, l.lineno, "REQ-OBJECTIVE",
                                f"{l.shown}: card text \"{m.group(0)}\" but the deck's Objective is "
                                f"{', '.join(x.shown for x, _ in objs)}", l.shown, l.dest))
    return out


def deployed_by_deck(cd, view):
    """A card of the other side is legitimate when a card in the deck (usually the Objective) deploys it, e.g.
    Imperial Occupation (V): "Deploy Hoth system, Ice Plains, and Main Power Generators (Light Side)" (coordinator,
    8 Dec 2026). True when another deck card's game text names this card's title (or its site name after ': ')."""
    names = {cd.title, base_title(cd.title)}
    names |= {n.split(": ", 1)[1] for n in list(names) if ": " in n}
    names = {n for n in names if len(n) > 3}
    for _, other in view:
        if other is None or other is cd or other.side == cd.side:
            continue
        g = other.game_text
        if any(re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", g, re.I) for n in names):
            return other.title
    return None


def rule_side(deck, view):
    out = []
    for l, cd in view:
        if cd is None or not cd.side or not deck.side or cd.side == deck.side:
            continue
        if cd.side not in ("Light", "Dark"):
            continue
        if deployed_by_deck(cd, view):
            continue
        out.append(Flag(deck.title, l.lineno, "OTHER-SIDE",
                        f"{l.shown} links {cd.w.get('page', l.dest)} (side={cd.side}) on a {deck.side} Side deck "
                        f"(link fixes: #1501)", l.shown, l.dest, sharded=False))
    return out


def rule_counts(deck, view):
    out = []
    seen = {}
    for l, cd in view:
        if l.part != "deck" or cd is None or cd.type != "Location" or not cd.unique:
            continue
        k = norm_title(cd.title)
        seen.setdefault(k, []).append(l)
    for k, ls in seen.items():
        n = sum(x.qty for x in ls)
        if n > 1:
            l = ls[-1]
            out.append(Flag(deck.title, l.lineno, "DUP-LOCATION",
                            f"{n}x {l.shown}: a unique (•) location (uniqueness=Unique); a second copy can never "
                            "deploy while the first is on table", l.shown, l.dest))
    sh = {}
    for l, cd in view:
        if l.part == "outside" and cd is not None and cd.type == "Defensive Shield":
            sh.setdefault(norm_title(cd.title), []).append(l)
    for k, ls in sh.items():
        if sum(x.qty for x in ls) > 1:
            out.append(Flag(deck.title, ls[-1].lineno, "DUP-SHIELD",
                            f"{ls[-1].shown} listed {sum(x.qty for x in ls)} times outside the deck (Defensive "
                            "Shields: one of each)", ls[-1].shown, ls[-1].dest))
    return out


# --------------------------------------------------------------------------------------------------------------
# Dates and pools

MON = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November "
                                      "December".split())}


def pdate(s):
    """First date in a 'released' field -> ('YYYY-MM-DD' | 'YYYY-MM' | 'YYYY', by?)."""
    s = unwiki(s or "")
    if not s:
        return None, False
    by = s.lower().startswith(("by", "before", "c.", "circa"))
    m = re.search(r"(\d{1,2}) ([A-Z][a-z]+) (\d{4})", s)
    if m and m.group(2) in MON:
        return f"{m.group(3)}-{MON[m.group(2)]:02d}-{int(m.group(1)):02d}", by
    m = re.search(r"([A-Z][a-z]+) (\d{4})", s)
    if m and m.group(1) in MON:
        return f"{m.group(2)}-{MON[m.group(1)]:02d}", by
    m = re.search(r"\b(19|20)\d\d\b", s)
    return (m.group(0), by) if m else (None, False)


def after(card_date: str, event_date: str) -> bool:
    """True only when the card date is provably after the event (compare at the shorter precision)."""
    if not card_date or not event_date:
        return False
    n = min(len(card_date), len(event_date))
    return card_date[:n] > event_date[:n]


def era(set_name: str) -> str:
    s = set_name or ""
    if s in ("Virtual Set 0",):          # Decipher's own virtual cards: legal in every format
        return "D"
    if s.startswith("Virtual Block") or s == "Virtual Shields":
        return "L"
    if re.match(r"Virtual Set \d+: ", s) or s == "Virtual Set: Defensive Shields":
        return "O"
    if s.startswith("Virtual Set") or s.startswith("Virtual"):
        return "M"
    return "D"


def pool_of(fmt: str):
    m = re.search(r"Original VS(\d+)", fmt)
    if m:
        return ("O", int(m.group(1)))
    m = re.search(r"Virtual Block (\d+)\.(\d+)", fmt)
    if m:
        return ("L", int(m.group(1)))
    if re.search(r"Premiere - (Death Star II|Reflections|Endor|Coruscant|Theed|Tatooine|Cloud City|Jabba)", fmt):
        return ("D", 0)
    return None


def in_pool(set_name: str, pool) -> bool:
    e = era(set_name)
    if e == "D":
        return True
    if pool[0] == "D":
        return False
    if pool[0] == "O" and e == "L":
        return True                       # Original VS sets became Virtual Blocks; the wiki's OVS pages are
                                          # incomplete, so only Modern (post-2014) cards prove an OVS pool error
    if e != pool[0]:
        return False
    if pool[0] == "O":
        return True
    if e == "O":
        m = re.match(r"Virtual Set (\d+): ", set_name)
        return (int(m.group(1)) if m else 0) <= pool[1]
    m = re.match(r"Virtual Block (\d+)", set_name)
    return (int(m.group(1)) if m else 0) <= pool[1]


def dated_into_pool(card: dict, pool, event_date: str) -> bool:
    """A card of a later release of the same era whose own date is on or before the event was in use already: preview
    cards (V9.1 Preview Set, July 2013: Much To Learn, You Still Have at the 2013 World Championship, which this wiki
    files under Premiere - Virtual Block 8.3; work#1545). Here a "by" date counts as the date: it is the latest the
    card can have appeared."""
    if era(card.get("set", "")) != pool[0] or pool[0] == "D":
        return False
    d, _ = pdate(card.get("released"))
    return bool(d and event_date and not after(d, event_date))


def rule_dates_pool(deck, view, universe, event_date: str):
    """CARD-AFTER-EVENT / NOT-IN-POOL only when NO card of that game title (same side, with or without (V), any
    family) was printed by the event / is in the pool: then the sheet cannot have meant it. A later version of a card
    that did exist is a link fix (VERSION-AFTER-EVENT, reported for #1544b / #1529b, not sharded)."""
    out = []
    pool = pool_of(deck.fmt)
    for l, cd in view:
        if cd is None or not cd.w or l.part != "deck":
            continue
        same = [x for x in universe.same_title(cd.title or l.shown, cd.side or deck.side)
                if x.get("page") != cd.w.get("page")] + [cd.w]      # the linked page's own (fresh) data wins
        d, by = pdate(cd.w.get("released"))

        def early(x):
            xd, xby = pdate(x.get("released"))
            return not xd or xby or not after(xd, event_date)
        if not any(early(x) for x in same):
            first = min(pdate(x.get("released"))[0] for x in same)
            out.append(Flag(deck.title, l.lineno, "CARD-AFTER-EVENT",
                            f"{l.shown}: no card of this title was printed by the event ({event_date}); earliest "
                            f"released={first} ({', '.join(sorted({x.get('page', '') for x in same})[:3])})",
                            l.shown, l.dest))
            continue
        if d and not by and after(d, event_date):
            out.append(Flag(deck.title, l.lineno, "VERSION-AFTER-EVENT",
                            f"{l.shown} links {cd.w.get('page')} (released={d}), dated after the event ({event_date}); "
                            "an earlier card of this title exists (link fix: #1544b / #1529b)", l.shown, l.dest,
                            sharded=False))
        if pool and not in_pool(cd.w.get("set", ""), pool) and not any(in_pool(x.get("set", ""), pool) or
                                                                        dated_into_pool(x, pool, event_date)
                                                                        for x in same):
            out.append(Flag(deck.title, l.lineno, "NOT-IN-POOL",
                            f"{l.shown}: no card of this title is in the {deck.fmt} pool (sets: "
                            f"{', '.join(sorted({x.get('set', '') for x in same}))})", l.shown, l.dest))
    return out


# --------------------------------------------------------------------------------------------------------------
# Titles

UNIDENTIFIED_RX = re.compile(r"(?i)not identified|unconfirmed|illegible|unread|as written|\?|no wiki page")


def rule_titles(deck, view, universe, freq):
    out = []
    for l, cd in view:
        raw = l.raw
        if UNIDENTIFIED_RX.search(raw) or l.group.startswith(("Not identified", "Unknown")):
            continue
        if cd is None:
            name = base_title(l.shown or l.dest)
            if not name or universe.is_title(name, deck.side):
                continue
            near = universe.near(name, deck.side)
            out.append(Flag(deck.title, l.lineno, "NO-SUCH-CARD",
                            f"'{l.shown or l.dest}' is not a {deck.side or ''} Side card title"
                            + (f"; nearest: {', '.join(near)}" if near else "")
                            + (" (numbered sheet list: #1529a)" if l.numbered else ""), l.shown, l.dest,
                            sharded=not l.numbered))
            continue
        if l.part != "deck":
            continue
        t = norm_title(base_title(cd.title or l.shown))
        f = freq.get((deck.side, t), 0)
        if f > 2:
            continue
        best = None
        for (side, other), g in freq.items():
            if side != deck.side or other == t or g < 15 * max(f, 1) or g < 15:
                continue
            if re.sub(r"\s*\(v\)", "", t) == re.sub(r"\s*\(v\)", "", other):
                continue                          # (V) or not is a version question, not a misreading
            r = difflib.SequenceMatcher(None, re.sub(r"\s*\(v\)", "", t), re.sub(r"\s*\(v\)", "", other)).ratio()
            if r >= 0.8 or (_initials(t) == _initials(other) and len(t.split()) >= 2 and r >= 0.65):
                if best is None or (r, g) > best[0]:
                    best = ((r, g), other)
        if best:
            out.append(Flag(deck.title, l.lineno, "NEAR-MISS",
                            f"{l.shown} is in {f} transcribed {deck.side} deck(s); '{universe.display(best[1])}' "
                            f"(similar title) is in {best[0][1]}: check the sheet's spelling", l.shown, l.dest))
    return out


def _initials(t: str) -> str:
    return "".join(w[0] for w in re.findall(r"[\w']+", t))
