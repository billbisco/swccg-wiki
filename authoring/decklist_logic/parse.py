"""Parse a transcribed decklist page (wikitext) into card lines (swccg-guild/work#1545).

A transcribed decklist is a page whose list was typed from a scanned deck sheet: it has a == Scan == section
(or a [[File:...]] scan image with a PDF reference). GEMP / web imports have no scan and are skipped.
"""
import re
from dataclasses import dataclass, field

CARDLINK_RX = re.compile(r"\{\{CardLink\|([^|}]+)(?:\|([^|}]*))?(?:\|label=([^}]*))?\}\}")
WIKILINK_RX = re.compile(r"\[\[([^\]|#]+)(?:\|([^\]]+))?\]\]")
QTY_RX = re.compile(r"^(\d+)\s*[x×]\s+", re.I)
SCAN_FILE_RX = re.compile(r"\[\[File:([^\]|]+\.(?:png|jpe?g|gif|webp))", re.I)
PDF_RX = re.compile(r"\[\[:?(?:File|Media):([^\]|]+\.pdf)", re.I)
SIDE_LINE_RX = re.compile(r"'''Side:?'''\s*:?\s*\[*(Light|Dark)\b")
SIDE_CAT_RX = re.compile(r"\[\[Category:(Light|Dark) Side decks\b")
FORMAT_RX = re.compile(r"'''Format:?'''\s*:?\s*\[\[([^\]|]+)")
DATE_RX = re.compile(r"'''Date:'''\s*(\d{4}-\d\d-\d\d)")


@dataclass
class Line:
    lineno: int          # 1-based line number in the page wikitext
    raw: str
    qty: int
    dest: str            # link target ('' for plain text)
    shown: str           # visible card name
    part: str            # 'deck' or 'outside'
    numbered: bool = False
    group: str = ""      # type heading in the table ('' for numbered lists)


@dataclass
class Deck:
    title: str
    text: str
    side: str | None
    fmt: str
    year: str
    date: str
    event: str
    lines: list = field(default_factory=list)
    scans: list = field(default_factory=list)
    pdfs: list = field(default_factory=list)

    def deck_lines(self):
        return [l for l in self.lines if l.part == "deck"]


def is_transcribed(text: str) -> bool:
    if re.search(r"^==\s*Scan\s*==", text, re.M):
        return True
    return bool(SCAN_FILE_RX.search(text) and PDF_RX.search(text))


def deck_side(text: str, title: str) -> str | None:
    seen = set(SIDE_LINE_RX.findall(text)) | set(SIDE_CAT_RX.findall(text))
    seen |= {{"LS": "Light", "DS": "Dark"}[w] for w in re.findall(r"\b(LS|DS)\b", title)}
    return seen.pop() if len(seen) == 1 else None


def parse_card_text(body: str):
    """'2x {{CardLink|T|img|label=L}}' -> (2, 'T', 'L'); plain text -> (1, '', text)."""
    body = body.strip()
    qty = 1
    m = QTY_RX.match(body)
    if m:
        qty, body = int(m.group(1)), body[m.end():]
    m = CARDLINK_RX.search(body)
    if m:
        dest = m.group(1).strip()
        return qty, dest, (m.group(3) or dest).strip()
    m = WIKILINK_RX.search(body)
    if m and not m.group(1).startswith(("File:", "Category:", "Media:")):
        dest = m.group(1).strip()
        return qty, dest, (m.group(2) or dest).strip()
    shown = re.sub(r"''+|<[^>]+>", "", body).strip()
    return qty, "", shown


def parse(title: str, text: str) -> Deck:
    side = deck_side(text, title)
    fm = FORMAT_RX.search(text)
    dm = DATE_RX.search(text)
    ym = re.match(r"(\d{4})\b", title) or re.search(r"\[\[Category:(\d{4})\]\]", text)
    em = re.search(r"\bat (?:the )?\[\[([^\]|]+)", text[:1500]) or re.search(r"'''Event:?'''\s*:?\s*\[\[([^\]|]+)", text)
    d = Deck(title=title, text=text, side=side, fmt=fm.group(1).strip() if fm else "",
             year=ym.group(1) if ym else "", date=dm.group(1) if dm else "", event=em.group(1).strip() if em else "")
    d.scans = SCAN_FILE_RX.findall(text)
    d.pdfs = PDF_RX.findall(text)
    lines = text.split("\n")
    state = None          # None, 'deck', 'outside'
    group = ""
    for i, l in enumerate(lines, 1):
        s = l.strip()
        if re.match(r"^==\s*Decklist\s*==", s):
            state = "deck"; continue
        if re.match(r"^===\s*Outside the deck", s) or re.match(r"^===\s*(Defensive Shields|Additional cards)", s, re.I):
            state = "outside"; continue
        if re.match(r"^==[^=]", s):
            state = None; continue
        if state is None:
            continue
        m = re.match(r"^'''([^']+)'''", s)
        if m:
            group = m.group(1)
            if state == "outside" and group.startswith("Not identified"):
                pass
            continue
        if re.match(r"^\*(?![*#])", s) or re.match(r"^#(?![#*])", s) or re.match(r"^\*[*#]", s):
            body = re.sub(r"^[*#]+", "", s).strip()
            if not body or body == "&nbsp;":
                continue
            qty, dest, shown = parse_card_text(body)
            part = state
            if state == "deck" and group.startswith(("Not identified", "Unknown")):
                part = "deck"
            d.lines.append(Line(i, l, qty, dest, shown, part, numbered=s.startswith("#"), group=group))
    return d
