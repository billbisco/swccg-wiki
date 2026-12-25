"""No decklist links a card version dated after its event (swccg-guild/work#1544, "Unless you think
they are time travelers, please apply this logic everywhere").

Data: version-dates.json (build with --build): one row per card page {page: [title, side, type, family, lo, hi, by,
source]}. A version's date is the |released= of its page, else the date of its column in Template:Card errata/<family>,
else (first printings) its set's release date; lo/hi are the first and last day the written date allows ("August 1997" ->
1997-08-01..1997-08-31); by = the date is "by D" (known to exist by D, maybe earlier).
Event dates come from the event page (Dates row of its infobox), else the deck's Published line, else its year.

Pre-release (swccg-guild/work#1547): a set page may record a pre-release or preview date (wikitable row "! Pre-release" /
"! Preview", or Set infobox |prerelease= / |preview=). Its first printings (not errata/remasters) were in players' hands
from that day: an event on or after it may link them (row field 10 = that date, None otherwise).

check(link page, event interval) ->
  ("ok", why)                        version dated on or before the event, or a first printing of a set whose
                                     pre-release / preview date is on or before the event
  ("move", target, why)              version provably dated after the event; target = latest version of the same
                                     family, side, game title and card type dated on or before the event
  ("late-no-target", why)            dated after the event but the family has no version of that title in force then
  ("undecided", why)                 the dates overlap (a month/year date, a "by" date after the event, an undated version)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "version-dates.json"
MONTHS = "January February March April May June July August September October November December".split()
MON = {m: i + 1 for i, m in enumerate(MONTHS)}
MDAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
# printings that are never the version a decklist means: foreign-language, alternate images, foils, oversized
VARIANT_RX = re.compile(r"\((?:[^()]*\b)?(?:AI|ALT|Holo AI|Japanese|German|French|Italian|Spanish|Foil|Oversized|Numbered|Premium"
                        r"|Original unnumbered|PC Gallery Text|Playtest|Design-Team|Promo)\b[^()]*\)")


# a later version of a printing: errata, remasters, revisions, PC images/slips/lists (page-title qualifier)
LATE_RX = re.compile(r"\((?:[^()]*\b)?(?:Errata|Remastered|Revised|PC \d{4}|E\d? card|slip|card list|Master List)\b[^()]*\)")


def title_year(page: str) -> str | None:
    """The year a version-page title names ("(PC Errata 2022 card)" -> 2022): the version is no older than that."""
    m = re.search(r"\((?:[^()]*\s)?((?:19|20)\d\d)(?:-\d\d)*\b[^()]*\)\s*$", page)
    return m.group(1) if m else None


def line(set_name: str) -> str:
    """Printing line: D(ecipher and PC errata of Decipher cards), O(riginal Virtual 2002-2008), L(egacy Virtual Blocks),
    M(odern Virtual Sets 0-..., D, P). A version is only ever moved to another of the same line."""
    s = set_name or ""
    if s.startswith("Virtual Block") or s == "Virtual Shields":
        return "L"
    if re.match(r"Virtual Set \d+: ", s) or s == "Virtual Set: Defensive Shields":
        return "O"
    if s.startswith("Virtual Set"):
        return "M"
    return "D"


def norm_title(t: str) -> str:
    return re.sub(r"[\s!?•.]+", " ", (t or "").replace("’", "'")).strip().casefold()


def _clean(s: str) -> str:
    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?(?:</ref>|$)", "", s or "", flags=re.S)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"<[^>]+>", " ", s).replace("&ndash;", "–").replace("&nbsp;", " ")
    return re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s).strip()


def interval(s: str, year_hint: str = "") -> tuple[str, str] | None:
    """('YYYY-MM-DD', 'YYYY-MM-DD'): first and last day a written date or date range allows; None when no date."""
    s = _clean(s)
    if not s or s.lower() == "none":
        return (f"{year_hint}-01-01", f"{year_hint}-12-31") if year_hint else None
    s = re.sub(r"\bDay \d+\b", " ", s)
    before = re.search(r"\(before (\d{1,2} )?([A-Z][a-z]+)( \d{4})?\)", s)
    if before and before.group(2) in MON:
        main = s[:before.start()]
        y = re.search(r"\d{4}", main)
        y = (before.group(3) or "").strip() or (y.group(0) if y else year_hint)
        if y:
            m = MON[before.group(2)]
            d = int(before.group(1)) if before.group(1) else MDAYS[m - 1]
            return f"{y}-01-01", f"{y}-{m:02d}-{d:02d}"
    s = re.split(r"\(|;|\. ", s)[0]
    dates, pend_days, cur = [], [], []
    for tok in re.finditer(r"\d{4}|\d{1,2}|[A-Z][a-z]+", s):
        w = tok.group(0)
        if len(w) == 4 and w.isdigit():
            if not cur and not pend_days:
                dates.append([None, None, w])
            for d in cur:
                d[2] = w
            for d in dates:
                if d[2] is None:
                    d[2] = w
            cur = []
        elif w.isdigit():
            pend_days.append(int(w))
        elif w in MON:
            new = [[d, MON[w], None] for d in pend_days] or [[None, MON[w], None]]
            pend_days = []
            dates += new
            cur += new
    if not dates:
        return (f"{year_hint}-01-01", f"{year_hint}-12-31") if year_hint else None
    lo, hi = [], []
    for d, m, y in dates:
        y = y or year_hint
        if not y:
            continue
        lo.append(f"{y}-{(m or 1):02d}-{(d or 1):02d}")
        hi.append(f"{y}-{(m or 12):02d}-{(d or (MDAYS[(m or 12) - 1])):02d}")
    return (min(lo), max(hi)) if lo else None


PRERELEASE_RX = re.compile(r"^! (?:Pre-?release|Preview)(?: date)?s?\s*\n\|\s*([^\n]*)|^\|\s*(?:pre-?release|preview)\s*=([^\n]*)",
                           re.M | re.I)


def set_prerelease(text: str):
    """First day of a set page's pre-release / preview date ('YYYY-MM-DD'), or None. The earliest of the rows given."""
    days = [iv[0] for m in PRERELEASE_RX.finditer(text or "") if (iv := interval(m.group(1) or m.group(2) or ""))]
    return min(days) if days else None


def is_by(s: str) -> bool:
    return bool(re.match(r"(?i)\s*by\b", _clean(s or "")))


class Versions:
    def __init__(self, rows: dict):
        self.rows = rows
        self.fam = {}
        for p, r in rows.items():
            self.fam.setdefault(r[3], []).append(p)

    @classmethod
    def load(cls, path: Path = DATA):
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def __contains__(self, p):
        return p in self.rows

    def date(self, p):
        r = self.rows[p]
        return r[4], r[5], r[6]

    def check(self, page: str, ev: tuple[str, str]):
        """See the module docstring. ev = (first day, last day) of the event."""
        r = self.rows.get(page)
        if not r or not ev:
            return ("ok", "not a card page" if not r else "no event date")
        title, side, typ, fam, lo, hi, by, src, ln = r[:9]
        if not lo:
            return ("undecided", f"{page} has no date")
        if hi <= ev[1]:
            return ("ok", f"dated {src}, event {ev[0]}..{ev[1]}")
        pre = r[10] if len(r) > 10 else None
        if pre and pre <= ev[1]:
            return ("ok", f"dated {src}; its set's pre-release/preview {pre} is on or before the event {ev[0]}..{ev[1]}")
        if lo <= ev[1]:
            return ("undecided", f"{page} ({src}) may predate the event {ev[0]}..{ev[1]}")
        cands = []
        for q in self.fam.get(fam, []):
            s = self.rows[q]
            if (q == page or norm_title(s[0]) != norm_title(title) or s[1] != side or s[2] != typ or s[8] != ln
                    or VARIANT_RX.search(q)):
                continue
            if not s[4]:
                return ("undecided", f"{page} ({src}) is after the event {ev[0]}..{ev[1]}; {q} has no date")
            if s[5] <= ev[0]:
                cands.append((s[5], q))
            elif s[4] <= ev[1] and not s[6]:
                return ("undecided", f"{page} ({src}) is after the event {ev[0]}..{ev[1]}; {q} ({s[7]}) may "
                                     "have been in force")
        if not cands:
            x = self.other_family(page, ev)
            if x:
                return ("move-other-family", x[0], x[1])
            return ("late-no-target", f"{page} ({src}) is after the event {ev[0]}..{ev[1]}; the family has no "
                                      f"{title} version of that line dated by then")
        cands.sort()
        top = [q for d, q in cands if d == cands[-1][0]]
        if len(top) > 1:
            return ("undecided", f"{page} ({src}) is after the event {ev[0]}..{ev[1]}; several versions dated "
                                 f"{cands[-1][0]}: " + " / ".join(top))
        return ("move", top[0], f"{page} ({src}) is after the event ({ev[0]}..{ev[1]}); {top[0]} "
                                f"({self.rows[top[0]][7]}) was in force")

    def other_family(self, page: str, ev: tuple[str, str]):
        """When the link's own family has no version of that title in force at the event: the one card of the same
        title, side, type and line from another family that was (its latest version dated by the event start), if exactly
        one family qualifies and nothing of that title may have appeared during the event. (target, why) or None."""
        title, side, typ, fam = self.rows[page][:4]
        ln = self.rows[page][8]
        if not hasattr(self, "_by_title"):
            self._by_title = {}
            for q, s in self.rows.items():
                self._by_title.setdefault((norm_title(s[0]), s[1], s[2], s[8]), []).append(q)
        fams = {}
        for q in self._by_title.get((norm_title(title), side, typ, ln), []):
            s = self.rows[q]
            if s[3] == fam or VARIANT_RX.search(q):
                continue
            if not s[4] or (s[4] <= ev[1] and s[5] > ev[0] and not s[6]):
                return None
            if s[5] <= ev[0]:
                fams.setdefault(s[3], []).append((s[5], q))
        if len(fams) != 1:
            return None
        cands = sorted(next(iter(fams.values())))
        top = [q for d, q in cands if d == cands[-1][0]]
        if len(top) != 1:
            return None
        return top[0], (f"{page} ({self.rows[page][7]}) is after the event ({ev[0]}..{ev[1]}) and its family has no "
                        f"{title} version dated by then; the only {side} Side {typ} of that title in force was "
                        f"{top[0]} ({self.rows[top[0]][7]})")


# ---- decklists -----------------------------------------------------------------------------------------------------
EVENT_DATES = HERE / "event-dates-all.json"
LINK_RX = re.compile(r"\{\{CardLink\|([^|}]+)\|([^|}]*)((?:\|[^}]*)?)\}\}|\[\[((?!:|(?i:file|image|media|category|template|user|help|talk):)[^\]|#]+)(?:\|([^\]]+))?\]\]")
_VS = None
_EV = None


def versions():
    """The Versions table from version-dates.json, or None when the file is not there."""
    global _VS
    if _VS is None:
        try:
            _VS = Versions.load()
        except Exception:  # noqa: BLE001
            _VS = False
    return _VS or None


def set_versions(vs) -> None:
    global _VS
    _VS = vs


def event_dates() -> dict:
    global _EV
    if _EV is None:
        try:
            _EV = json.loads(EVENT_DATES.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _EV = {}
    return _EV


def deck_event(text: str) -> str | None:
    """The event page a decklist names: the Event line, else the first year-titled link in the intro."""
    m = re.search(r"^\* '''Event:?'''\s*:?\s*\[\[([^\]|]+)", text, re.M)
    if m:
        return m.group(1).strip()
    if "'''Published:'''" in text:
        return None
    intro = text.split("== Deck info ==")[0]
    m = re.search(r" at (?:the )?\[\[(\d{4}[^\]|]*)", intro) or re.search(r"\[\[(\d{4} [^\]|]*)", intro)
    return m.group(1).strip() if m else None


def deck_interval(text: str, title: str = "", given: str = "", events: dict | None = None):
    """((first day, last day), how) of a decklist's event: given ('YYYY-MM-DD' or 'lo..hi'), else the event page's
    dates (event-dates-all.json), else the Published line, else the year category / title year."""
    if given:
        lo, _, hi = given.partition("..")
        iv = interval(lo) if not re.fullmatch(r"\d{4}-\d\d-\d\d", lo) else (lo, lo)
        if hi and iv:
            iv = (iv[0], hi)
        if iv:
            return iv, "given"
    ev = deck_event(text)
    evs = event_dates() if events is None else events
    if ev and evs.get(ev):
        return tuple(evs[ev]), "event " + ev
    m = re.search(r"^\* '''Published:'''\s*([^\n(]*)", text, re.M)
    if m and interval(m.group(1)):
        return interval(m.group(1)), "published " + m.group(1).strip()
    m = re.search(r"\[\[Category:(\d{4})\]\]", text) or re.match(r"(\d{4})\b", title or "")
    if m:
        return (m.group(1) + "-01-01", m.group(1) + "-12-31"), "year " + m.group(1)
    return None, "no date"


def deck_scope(text: str) -> tuple[int, int]:
    """Deck info through the end of the Decklist section (the deck table and Outside the deck)."""
    a = text.find("== Deck info ==")
    s = text.find("== Decklist ==")
    if s < 0:
        return (max(a, 0), len(text) if a >= 0 else 0)
    b = re.search(r"\n== [^=]+ ==", text[s + 5:])
    return (a if 0 <= a < s else s, s + 5 + b.start() if b else len(text))


SE_TITLES = ("Knowledge And Defense (V)", "Anger, Fear, Aggression (V)")
SE_LINE_RX = re.compile(r"^\* '''Starting (?:Effect|Card|Interrupt)s?:?'''[^\n]*", re.M)


def starting_effect_titles(text: str, vs) -> set:
    """Game titles of K&D (V) / AFA (V) and of the Effect or Shield on the Starting Effect / Starting Card lines: their
    versions are checked by STARTING-EFFECT-VERSION (starting_effect_versions.py; work#1526, #1544 part a)."""
    out = {norm_title(t) for t in SE_TITLES}
    for ln in SE_LINE_RX.findall(text):
        for m in LINK_RX.finditer(ln):
            d = (m.group(1) or m.group(4)).strip()
            if d in vs and vs.rows[d][2] in ("Effect", "Defensive Shield"):
                out.add(norm_title(vs.rows[d][0]))
    return out


def deck_findings(text: str, title: str = "", given: str = "", vs=None, skip=frozenset(), starting=True):
    """[(link dict, result)] for every card link in the deck part whose version is not provably in force at the event.
    Results 'undecided' whose link may predate the event are dropped (not provably after it). starting=False leaves
    out the starting-Effect links (starting_effect_titles)."""
    vs = vs or versions()
    if not vs:
        return [], None
    iv, how = deck_interval(text, title, given)
    if not iv:
        return [], (None, how)
    out = []
    se = set() if starting else starting_effect_titles(text, vs)
    a, b = deck_scope(text)
    for m in LINK_RX.finditer(text, a, b):
        d = (m.group(1) or m.group(4)).strip()
        if d not in vs or d in skip or norm_title(vs.rows[d][0]) in se:
            continue
        r = vs.check(d, iv)
        if r[0] == "ok" or (r[0] == "undecided" and ("may predate" in r[-1] or r[-1] == d + " has no date")):
            continue
        out.append((dict(dest=d, raw=m.group(0), span=(m.start(), m.end()), cardlink=bool(m.group(1)),
                         image=(m.group(2) or "").strip(), label=(m.group(5) or "") if not m.group(1) else
                         (re.search(r"\|label=([^|}]*)", m.group(3) or "") or [None, ""])[1]), r))
    return out, (iv, how)


def lint(text: str, title: str = "", given: str = "", skip=frozenset()) -> list[str]:
    """VERSION-AFTER-EVENT warnings (decklist_lint.py). Starting-Effect links are left to STARTING-EFFECT-VERSION."""
    found, info = deck_findings(text, title, given, skip=skip, starting=False)
    out, seen = [], set()
    for lk, r in found:
        if lk["dest"] in seen:
            continue
        seen.add(lk["dest"])
        iv = info[0]
        if r[0].startswith("move"):
            out.append(f"VERSION-AFTER-EVENT  links {lk['dest']}, dated after the event ({iv[0]}..{iv[1]}): link "
                       f"{r[1]}, the version in force then (work#1544)")
        else:
            out.append(f"VERSION-AFTER-EVENT  links {lk['dest']}, dated after the event ({iv[0]}..{iv[1]}); no version "
                       f"to move to: {r[-1]} (listed, work#1544)")
    return out
