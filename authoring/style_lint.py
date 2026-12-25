#!/usr/bin/env python3
"""Pre-save style lint for wiki.swccg.com articles (SWCCG Wiki:Style guide).

Usage:
  style_lint.py "Page title"            # lint current revision, compare to previous
  style_lint.py page.wiki [--title T]   # lint a local draft; with --title, compare to live page
Exit 1 if any flag is raised by default. An explicitly approved publication
manifest can admit registered preservation-pending objects; raw flags remain in
the report and unrelated lint errors still block. See docs/publication-preservation.md.

No sentence- or quote-length limit: "If we need more words, do more words."
Clarity and full understanding come first; long sentences and quotes are fine when needed.
Verbatim text inside <blockquote>...</blockquote> (multi-line, nested) or <nowiki> is the source's own words:
the banned-word check, the WORDS count and the SERVICE prose check skip it; ARCHIVE, EMAIL, REF and HEADING still run.

Citation checks (SWCCG Wiki:Style guide):
  ARCHIVE  every external URL cited on the page (<ref>, list items, body, External links) needs a
           Preserved copy: a web.archive.org/web/<14 digits>/<url> or archive.org/details link.
           A URL inside a <ref> needs the copy inside that same <ref>; a URL anywhere else passes
           if its own line has a copy or the same URL has a Wayback copy anywhere on the page. A Wayback
           capture of swccg.com/snapshots/forum/tNNNNN.html (or forum-tNNNNN.html) counts as a copy of
           forum.starwarsccg.org viewtopic.php?t=NNNNN, and one of swccg.com/snapshots/pc/<slug>.html as a
           copy of the www.starwarsccg.org URL ending in /<slug>/ (Chief, 2026-10-20).
           Skipped: wiki.swccg.com, swccg.com/images and the archive links themselves.
           Exempt: the Main Page (its body links are navigation to live resources, not
           citations; Chief, 2026-10-20). Its URLs are still queued for Wayback.
           Talk pages (Chief, 2026-10-20): a URL passes if a Preserved copy of it appears anywhere
           on the page, including a Wayback capture of swccg.com/snapshots/forum/tNNNNN.html for a
           forum.starwarsccg.org viewtopic.php?t=NNNNN link, and of swccg.com/snapshots/pc/<slug>.html
           for a www.starwarsccg.org URL whose last path segment is <slug>.
  LINK     an external link whose address is missing: "[ swccg.com snapshot]" or "Preserved copy: ." (the address was
           empty when a script wrote the text). Put the address in, or take the link out.
  METHOD   a sentence about the wiki's own method ("so it is its own version", "The image here is", "It is known from X's
           tournament report"); state the fact and leave the source to the <ref> (swccg-guild/work#1754).
Information only (printed, never counted as a flag, never changes the exit code):
  QUOTES   a straight ' or " in |game_text= or |lore= of a {{Card}} page (swccg-guild/work#1382, the project's
           Option B: game text and lore keep apostrophes and quote marks exactly as the card prints them,
           curly ’ ‘ “ ” or straight). Check the card: type the curly marks it prints, or, when the card
           really prints straight marks, record that on the page with |straight_quotes=yes (both fields)
           or |straight_quotes=game_text / lore, and the field is skipped (see Template:Card/doc).
           Not counted: '' and ''' italics/bold, tag attributes, comments, <ref>s, templates, link targets.
Talk pages (Chief, 2026-10-20): signed comments by other accounts are their authors' words. The
  banned-word and hedge checks skip any comment whose signature is not the bot's own
  (Comlink Cursor); the bot's comments, unsigned text and the other checks still apply.
  EMAIL    personal or possibly-live email addresses, plain, mailto: or obfuscated. Only the exact kept
           organizational addresses pass, or a line marked "<!-- email-ok: reason -->" with a non-empty reason.
  REF      a <ref> with no URL and no source text.
  HEADING  a == Sources == section on a page that is not a deck, event, card, set-table or tournament-report page
           and carries no <!-- whole-source --> marker (a page that transcribes one source whole).
           Deck/event pages are detected by category: Decklists, Dark Side decks, Light Side decks, GEMP
           importable decklists, Tournaments, Championships, World Championships, Events,
           Retro League, Tournament reports (in the wikitext, plus the live page's categories when linting by title).
           Card pages ({{Card}} or Category:Cards) and set-table pages (Category:Sets or any
           "... sets" category) may also keep Sources.
           Only a heading written in the page's own wikitext fails. A heading a template generates
           (Template:Card's == Sources ==, inside <includeonly>) is exempt, both on the template
           page and on the pages that transclude it (Chief, 2026-10-20).
"""
import json, re, sys, urllib.parse, urllib.request, argparse, os
from pathlib import Path

API = "https://wiki.swccg.com/api.php"
BANNED = ["note", "research", "this pass", "not found", "no source", "unverified", "soft", "reportedly",
          "appears to", "appear to", "it is unclear", "unclear", "pending", "inferred", "is said to",
          "allegedly", "apparently", "possibly", "probably", "likely", "seems", "gaps", "we ", "this page",
          "this article", "see talk", "according to sources"]
BAD_HEADINGS = {"gaps", "notes", "research", "open questions", "sources", "research notes", "notes and gaps"}
CAPTION_WORDS = ["shows", "showing", "visible", "left", "right", "pictured", "depicts", "seen", "background",
                 "foreground", "top", "bottom", "behind"]
MAX_CAPTION = 12

IDENTIFICATION_POSITION = re.compile(
    r"\[\[(?P<target>[^\[\]|\n]+)(?:\|(?P<label>[^\[\]|\n]+))?\]\]\s*"
    r"\((?:(?P<ordinal>first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|"
    r"tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|"
    r"eighteenth|nineteenth|twentieth|[1-9]\d*(?:st|nd|rd|th)?)\s+from\s+(?:the\s+)?)?"
    r"(?P<side>left|right)\)", re.I)
ORDERED_GROUP_INTRO = re.compile(
    r"\A[ \t]*(?P<top>Top)[ \t]+(?P<count>[1-9][0-9]*),[ \t]+"
    r"from[ \t]+(?P<side>left|right):[ \t]*", re.I)
IDENTIFICATION_SUBJECT = re.compile(
    r"\[\[(?P<target>[^\[\]|\n]+)(?:\|(?P<label>[^\[\]|\n]+))?\]\]")


def plain_caption(caption):
    return re.sub(r"\[\[[^|\]]*\|([^\]]*)\]\]|\[\[([^\]]*)\]\]",
                  lambda m: m.group(1) or m.group(2), caption)


def _is_identification_subject(target, label):
    target = target.strip()
    return bool(target and ':' not in target and not target.startswith('#')
                and (label is None or label.strip()))


def _mask_ordered_group_intro(caption):
    """Mask an identification intro only for a complete, counted link list."""
    intro = ORDERED_GROUP_INTRO.match(caption)
    if not intro:
        return caption
    subjects = caption[intro.end():]
    links = list(IDENTIFICATION_SUBJECT.finditer(subjects))
    # Compare decimal strings instead of parsing an arbitrarily large integer.
    if len(links) < 2 or intro.group('count') != str(len(links)):
        return caption
    end = 0
    for index, link in enumerate(links):
        separator = r"[ \t]*" if index == 0 else r"[ \t]*,[ \t]*"
        if not re.fullmatch(separator, subjects[end:link.start()]):
            return caption
        if not _is_identification_subject(link.group('target'), link.group('label')):
            return caption
        end = link.end()
    if not re.fullmatch(r"[ \t]*\.?[ \t]*", subjects[end:]):
        return caption
    masked = list(caption)
    for token in ('top', 'side'):
        start, end = intro.span(token)
        masked[start:end] = ' ' * (end - start)
    return ''.join(masked)


def _mask_tournament_stages(caption):
    """Treat Top N at a dated event link as a stage, not a location."""
    protected = [m.span() for m in re.finditer(
        r'<!--.*?(?:-->|\Z)|<nowiki\b(?![^>]*?/\s*>)[^>]*>.*?(?:</nowiki\s*>|\Z)',
        caption, re.I | re.S)]
    masked = list(caption)
    for link in IDENTIFICATION_SUBJECT.finditer(caption):
        target, label = link.group('target', 'label')
        if (not re.match(r'(?:19|20)[0-9]{2}[ _]+\S', target.strip())
                or re.search(r'[<>{}]', target)
                or (label is not None and not label.strip())
                or (label is not None and re.search(r'[<>{}]', label))
                or any(start <= link.start() < end for start, end in protected)
                or (link.start() and caption[link.start() - 1] == '[')
                or (link.end() < len(caption) and caption[link.end()] == ']')):
            continue
        # A descriptive link label (or its displayed article title) may end in
        # the stage; alternatively, the stage can follow the event link.
        start, end = link.span('label' if label is not None else 'target')
        stage = re.search(r'\b(?P<top>Top)[ \t]+[1-9][0-9]*[ \t]*\.?[ \t]*\Z',
                          caption[start:end], re.I)
        if stage:
            a, b = stage.span('top')
            masked[start + a:start + b] = ' ' * (b - a)
        stage = re.match(r'[ \t]+(?P<top>Top)[ \t]+[1-9][0-9]*\b(?!\.[0-9])',
                         caption[link.end():], re.I)
        if stage:
            a, b = stage.span('top')
            masked[link.end() + a:link.end() + b] = ' ' * (b - a)
    return ''.join(masked)


def caption_description_text(caption):
    """Exclude linked positions, counted group intros and dated-event stages.

    Word limits still use the complete caption; source accuracy is checked by
    the publisher, not inferred from this syntactic allowance.
    """
    def mask_side(match):
        if not _is_identification_subject(match.group('target'), match.group('label')):
            return match.group(0)
        ordinal = match.group('ordinal') or ''
        number = re.fullmatch(r'([1-9]\d*)(st|nd|rd|th)?', ordinal, re.I)
        if number and number.group(2):
            n = int(number.group(1)[-2:])
            suffix = 'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
            if number.group(2).lower() != suffix:
                return match.group(0)
        start, end = (offset - match.start() for offset in match.span('side'))
        return match.group(0)[:start] + ' ' * (end - start) + match.group(0)[end:]

    identification = _mask_ordered_group_intro(_mask_tournament_stages(caption))
    return plain_caption(IDENTIFICATION_POSITION.sub(mask_side, identification))

def fetch(title, n=2):
    q = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "revisions", "rvprop": "content|ids",
                                "rvslots": "main", "rvlimit": n, "format": "json", "formatversion": 2})
    req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "swccg-style-lint/1.0"})
    p = json.load(urllib.request.urlopen(req, timeout=60))["query"]["pages"][0]
    return [(r["revid"], r["slots"]["main"]["content"]) for r in p.get("revisions", [])]

def captions(t):
    out = []
    for m in re.finditer(r"\[\[(?:File|Image):[^\[\]]*?(?:\[\[[^\]]*\]\][^\[\]]*?)*\]\]", t):
        parts = re.split(r"\|(?![^\[]*\]\])", m.group(0)[2:-2])
        cap = [p for p in parts[1:] if not re.fullmatch(r"\s*(thumb|thumbnail|frame|frameless|left|right|center|none|upright[=\d.]*|\d+(x\d+)?px|alt=.*|link=.*)\s*", p)]
        if cap: out.append(cap[-1])
    for g in re.finditer(r"<gallery[^>]*>(.*?)</gallery>", t, re.S):
        for line in g.group(1).splitlines():
            if "|" in line: out.append(line.split("|", 1)[1])
    return out

BLOCKQUOTE_TAG = re.compile(r"<(/?)blockquote\b[^>]*>", re.I)

def strip_blockquotes(t):
    """Blank out each outermost <blockquote>...</blockquote>, nested ones included and across lines.
    An opening tag with no matching close is left alone, so a broken tag never hides the rest of the page."""
    out, depth, start, last = [], 0, 0, 0
    for m in BLOCKQUOTE_TAG.finditer(t):
        if not m.group(1):
            if depth == 0: start = m.start()
            depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                out.append(t[last:start] + " ")
                last = m.end()
    out.append(t[last:])
    return "".join(out)

def body(t):
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    # Verbatim text (via Chief 2026-10-26): quoted report text and interview quotes
    # sit in <blockquote> or a <nowiki> block and are the source's own words, not the page's prose.
    t = strip_blockquotes(t)
    t = re.sub(r"<nowiki>.*?</nowiki>", " ", t, flags=re.S | re.I)
    t = re.sub(r"<ref[^>/]*/>", " ", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", " ", t, flags=re.S)
    t = re.sub(r"<references[^>]*>.*?</references>|<references\s*/>", " ", t, flags=re.S)
    t = re.sub(r"<gallery[^>]*>.*?</gallery>", " ", t, flags=re.S)
    for _ in range(3): t = re.sub(r"^\{\|(?:(?!^\{\|).)*?^\|\}", " ", t, flags=re.S | re.M)
    for _ in range(3): t = re.sub(r"\{\{[^{}]*\}\}", " ", t)
    for _ in range(3): t = re.sub(r"\[\[(?:File|Image|Category):[^\[\]]*(?:\[\[[^\]]*\]\][^\[\]]*)*\]\]", " ", t)
    # drop See also / References sections entirely; External links stays in,
    # minus its link titles (those are the linked page's own wording)
    t = re.sub(r"^==\s*(?:See also|References)\s*==.*?(?=^==[^=]|\Z)", " ", t, flags=re.M | re.S | re.I)
    t = re.sub(r"(^==\s*External links\s*==.*?)(?=^==[^=]|\Z)",
               lambda m: re.sub(r"\[https?://[^\]]*\]", " ", m.group(1)), t, flags=re.M | re.S | re.I)
    t = re.sub(r"\[\[[^|\]]*\|([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\s([^\]]*)\]", r"\1", t)
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = re.sub(r"'''?|<[^>]+>|^[*#:;]+", "", t, flags=re.M)
    return t

def words(t): return len(re.findall(r"[A-Za-z0-9][\w'’.-]*", re.sub(r"^=+.*?=+\s*$", "", t, flags=re.M)))

def unquote(t):
    return re.sub(r"\"[^\"\n]*\"|“[^”\n]*”", " ", t)

def is_list_page(title, text):
    return bool(title and "/" in title) or body(text).lstrip().lower().startswith("this page lists")

# Deck and event pages keep a == Sources == list (decklist URL + Preserved copy); no other page does.
SOURCES_CATEGORIES = {"decklists", "dark side decks", "light side decks", "gemp importable decklists",
                      "tournaments", "championships", "world championships", "events", "retro league",
                      # pages that transcribe one source whole (via Chief 2026-10-26)
                      "tournament reports"}

def page_categories(text):
    return {re.sub(r"[\s_]+", " ", c).strip().lower()
            for c in re.findall(r"\[\[\s*Category\s*:\s*([^\]|]+)", text, re.I)}

# Pages whose body links are navigation, not citations (Chief, 2026-10-20): no ARCHIVE check.
ARCHIVE_EXEMPT_TITLES = {"main page"}

def norm_title(title):
    return re.sub(r"[\s_]+", " ", title or "").strip().lower()

def archive_exempt(title):
    return norm_title(title) in ARCHIVE_EXEMPT_TITLES

def own_headings(text):
    """Headings written in the page's own wikitext. Template output (the <includeonly> part of a
    template page) is not the page's own heading: it renders on the pages that transclude it."""
    t = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    t = re.sub(r"<includeonly>.*?(?:</includeonly>|\Z)", " ", t, flags=re.S | re.I)
    return re.findall(r"^=+\s*(.*?)\s*=+\s*$", t, re.M)

# (Sources vs References): a Sources list is also allowed on pages that transcribe a
# single source: card pages (pages using Template:Card, or in Category:Cards) and set-table pages
# (Category:Sets or any "... sets" category, e.g. Decipher sets, Virtual Legacy sets).
CARD_TEMPLATE_RX = re.compile(r"\{\{\s*(?:Template\s*:\s*)?Card\s*(?:\||\n|\}\})", re.I)
CARD_CATEGORIES = {"cards"}

def is_set_category(c):
    return c == "sets" or c.endswith(" sets")

# (via Chief 2026-10-26): any page that transcribes one source whole may keep a Sources
# list. When no category says so (e.g. a magazine article transcribed section by section), the page
# carries an explicit marker comment, <!-- whole-source -->, the same way "email-ok" marks a line.
WHOLE_SOURCE_RX = re.compile(r"<!--\s*whole-source\s*-->", re.I)

def is_whole_source(text):
    return bool(WHOLE_SOURCE_RX.search(text or ""))

def allows_sources(text, cats=None):
    have = page_categories(text) | {re.sub(r"^Category:", "", c, flags=re.I).strip().lower() for c in (cats or ())}
    if have & (SOURCES_CATEGORIES | CARD_CATEGORIES) or any(is_set_category(c) for c in have):
        return True
    if is_whole_source(text):
        return True
    return bool(CARD_TEMPLATE_RX.search(re.sub(r"<!--.*?-->", " ", text, flags=re.S)))


# Preserved copies: every cited external URL needs a Wayback / archive.org copy.
URL_RX = re.compile(r"https?://[^\s\[\]|<>\"{}]+", re.I)
ARCHIVE_LINK_RX = re.compile(r"https?://(?:web\.archive\.org/web/\d{14}(?:[a-z]{2}_)?/\S|archive\.org/details/\S)", re.I)
WAYBACK_RX = re.compile(r"https?://web\.archive\.org/web/\d{14}(?:[a-z]{2}_)?/((?:https?://)?[^\s\[\]|<>\"{}]+)", re.I)
SKIP_URL_RX = re.compile(r"https?://(?:[\w-]+\.)*(?:archive\.org|archive\.ph|archive\.today|archive\.is|archive\.li|"
                         r"wiki\.swccg\.com)(?=[/:?#]|$)|https?://(?:www\.)?swccg\.com/images/", re.I)
REF_RX = re.compile(r"<ref\b[^>]*?(?<!/)>(.*?)</ref\s*>", re.S | re.I)

def clean_url(u):
    u = u.replace("&amp;", "&")
    while u and u[-1] in ".,;:!?'\u2019\"":
        u = u[:-1]
    while u.endswith(")") and u.count(")") > u.count("("):
        u = u[:-1]
    return u

def norm_url(u):
    u = clean_url(u).split("#", 1)[0]
    u = re.sub(r"^(?:https?:)?//", "", u, flags=re.I)
    u = re.sub(r"^www\.", "", u, flags=re.I)
    host, _, rest = u.partition("/")
    host = host.lower().split(":", 1)[0]
    if host == "x.com": host = "twitter.com"   # same site: a twitter.com capture covers an x.com link (Chief, 2026-10-21)
    return (host + ("/" + rest if rest else "")).rstrip("/")

def cited_units(text):
    """(kind, text) units: each <ref> body, then each remaining line that carries a URL."""
    t = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    t = re.sub(r"<nowiki>.*?</nowiki>", " ", t, flags=re.S | re.I)
    for m in REF_RX.finditer(t):
        yield "ref", m.group(1)
    for line in REF_RX.sub(" ", t).splitlines():
        if URL_RX.search(line):
            yield "line", line

# Talk pages (Chief, 2026-10-20): a Preserved copy anywhere on the page counts, and a capture of the
# swccg.com forum snapshot (forum/tNNNNN.html, or the older flat forum-tNNNNN.html) covers that thread.
FORUM_THREAD_RX = re.compile(r"^forum\.starwarsccg\.org/viewtopic\.php\?(?:[^#]*&)?t=(\d+)(?:[&#]|$)", re.I)
FORUM_SNAPSHOT_RX = re.compile(r"^swccg\.com/snapshots/forum[/-]t(\d+)\.html$", re.I)
# Players Committee posts (archiving.md "Players Committee news"): the snapshot is pc/<post-slug>.html, where
# <post-slug> is the last path segment of the www.starwarsccg.org URL. Checked against every live-URL +
# snapshot-capture pair in the wiki backup (pages/, 2026-10-21: 5,282 pairs, no exceptions).
PC_POST_RX = re.compile(r"^starwarsccg\.org/(?:[^?#]*/)?([^/?#]+)$", re.I)
PC_SNAPSHOT_RX = re.compile(r"^swccg\.com/snapshots/pc/([^/?#]+)\.html$", re.I)
# The bare host (http(s)://(www.)starwarsccg.org, with or without the trailing slash) has no slug. Its snapshot
# is pc/home.html ("snapshot-of: https://www.starwarsccg.org/"), Wayback 20261020234753, which deleted it from the
# VPS after verification (snapshots/DELETED-after-wayback.log). Chief, 2026-10-20.
PC_HOME_HOST = "starwarsccg.org"
PC_HOME_SLUG = "home"

def archive_keys(url):
    """Keys under which a cited URL counts as archived: its normalised URL, plus its forum thread."""
    n = norm_url(url)
    keys = {n}
    m = FORUM_THREAD_RX.match(n) or FORUM_SNAPSHOT_RX.match(n)
    if m: keys.add(f"forum-thread:{m.group(1)}")
    m = PC_POST_RX.match(n) or PC_SNAPSHOT_RX.match(n)
    if m: keys.add(f"pc-post:{m.group(1).lower()}")
    if n == PC_HOME_HOST: keys.add(f"pc-post:{PC_HOME_SLUG}")
    return keys

def archive_flags(text, talk=False):
    # A capture of the swccg.com snapshot counts like a direct capture of the forum thread / PC post it
    # preserves, on articles and Talk pages alike (Chief, 2026-10-20).
    archived = set().union(*(archive_keys(m.group(1)) for m in WAYBACK_RX.finditer(text)))
    out, seen = [], set()
    for kind, unit in cited_units(text):
        unit_has_copy = bool(ARCHIVE_LINK_RX.search(unit))
        for raw in URL_RX.findall(unit):
            url = clean_url(raw)
            if SKIP_URL_RX.match(url) or url in seen:
                continue
            if talk and (unit_has_copy or archive_keys(url) & archived):
                continue
            if kind == "ref":
                if unit_has_copy: continue
                msg = f"ARCHIVE  <ref> cites {url} with no Preserved copy (Wayback/archive.org) in the same <ref>"
            else:
                if unit_has_copy or archive_keys(url) & archived: continue
                msg = f"ARCHIVE  {url} has no Preserved copy (Wayback/archive.org) on the page"
            seen.add(url); out.append(msg)
    return out


# Personal email addresses (swccg-guild/work#1659). The shared check in email_check.py flags every
# address except the exact allowlist of kept organizational addresses; see that module for the rule.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from email_check import email_flags, ALLOWED_ADDRESSES  # noqa: E402,F401


# A link written without its address. A script that fills "[%s label]" with an empty value leaves "[ label]",
# which readers see as plain text in brackets (swccg-guild/work#1825). [[ page]] and code are not external links.
EMPTY_LINK_RX = re.compile(r"(?<!\[)\[[ \t]+(?=[^\s\[\]|=])[^\[\]|=\n]{2,80}\](?!\])")
EMPTY_COPY_RX = re.compile(r"Preserved copy:[ \t]*(?:\[[ \t]*\]|\.(?=\s|<|$)|(?=</ref)|$)", re.I | re.M)


def empty_link_flags(text):
    t = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    t = re.sub(r"<(nowiki|pre|code|syntaxhighlight|math|blockquote)\b[^>]*>.*?</\1\s*>", " ", t, flags=re.S | re.I)
    hits = [m.group(0) for rx in (EMPTY_LINK_RX, EMPTY_COPY_RX) for m in rx.finditer(t)]
    return [f"LINK     link without an address: {h.strip()[:90]}" for h in dict.fromkeys(hits)]


def ref_flags(text):
    out = []
    t = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    for m in REF_RX.finditer(t):
        b = m.group(1)
        if URL_RX.search(b): continue
        plain = re.sub(r"\[\[[^|\]]*\|([^\]]*)\]\]", r"\1", b)
        plain = re.sub(r"<[^>]+>|'{2,}|[{}\[\]|=]", " ", plain)
        if len(re.findall(r"[^\W\d_]{2,}", plain)) < 2:
            out.append(f"REF      <ref> has no URL and no source text: {' '.join(m.group(0).split())[:90]}")
    return out


# Service rule: any service named in a person page's prose needs a row in == Service ==.
SERVICE_TERMS = {
    "tournament director": r"tournament director|\bTDs?\b|TD'?d",
    "judge": r"\b(?:was|is|as|became) an? (?:head )?judge\b|\bjudged (?:at|the)\b|\bjudging at\b",
    "Squadron": r"\bSquadron Member\b(?! tables?| lists?| roster)|\b(?:Red|Gold|Blue|Green|Bravo|Rogue) \d+\b(?!'s)|\bSquadron Leader|\bGold Leader",
    "volunteer": r"\bvolunteer(?:ed|s)?\b",
    "Players Committee": r"\b(?:member|volunteer|advocate|chair)s? (?:of|for|on) the Players'? Committee|\bPC (?:member|advocate|chair)|(?<![-\d] )(?<!-)\badvocate\b(?! award)(?!\))",
    "Decipher": r"\bDecipherian\b|worked (?:at|for) Decipher|Decipher employee|(?<!independent )Decipher staff(?:er)?\b(?! [A-Z][a-z]+ [A-Z])",
    "host": r"\bhost(?:ed|s|ing)? (?:a|an|the|three|two|several|\d+)\b|\boriginal host\b",
    "organizer": r"\borganiz(?:ed|er|es|ing) (?:the|a|an)\b|\b(?:league|event|tournament)'?s? organizer\b|\bran (?:the|an|a)\b",
    "GEMP/dev": r"\bslicer\b|\bdeveloper\b|\bcoder\b|\bprogrammer\b",
}
SERVICE_ACCEPT = {
    "tournament director": r"tournament director|\bTDs?\b|\bran\b|organi[sz]|director|host",
    "judge": r"judge",
    "Squadron": r"Squadron",
    "volunteer": r"Players'? Committee|\bPC\b|Advocate|orgchart|organi[sz]ation chart|team|Council|volunteer|Squadron",
    "Players Committee": r"Players'? Committee|\bPC\b|Advocate|orgchart|organi[sz]ation chart|team|Council",
    "Decipher": r"Decipher",
    "host": r"host|organi[sz]|\bran\b|director",
    "organizer": r"host|organi[sz]|\bran\b|director",
    "GEMP/dev": r"GEMP|slicer|develop|coder|program",
}
def is_person_page(text):
    if re.search(r"\[\[Category:(?:Teams|Star Wars CCG teams|Organizations)\b", text, re.I): return False
    lead = body(text).lstrip()[:300]
    # handle redirects-in-prose and articles about a feature/card are not person pages
    if re.search(r"^[^\n.]{0,80}? is (?:the (?:forum |GEMP |online )?handle of|an? (?:[\w-]+ ){0,4}(?:feature|article|card|interview|poll)\b)", lead): return False
    return bool(re.search(r"\[\[Category:(?:Players|People|Decipher Squadron Members|Decipherians|Tournament Directors)\s*(?:\||\]\])", text, re.I)) or "== Tournament Results ==" in text or "== Squadron listing ==" in text

# A role noun attached directly to a wikilink to someone else describes that person, not the page's
# subject (Chief, 2026-10-25): 'Super Volunteer ("Super Vol") [[Kim Burns]]' and '[[X]], a volunteer'.
# Only role nouns, only directly attached, only links to another person's page (not the page title,
# no namespace, no digits).
ROLE_NOUN = (r"(?:volunteer|tournament director|TD|judge|organi[sz]er|host|advocate|Squadron Member|"
             r"Decipher staff(?:er)?|developer|coder|programmer|slicer)s?")
ROLE_BEFORE_LINK_RX = re.compile(r"\b(?:[A-Z][\w-]* )?(?i:" + ROLE_NOUN + r")(?:\s*\(\s*\"[^\"\n]*\"\s*\))?\s*$")
ROLE_AFTER_LINK_RX = re.compile(r"^,\s+(?:an?|the)\s+(?:[\w'-]+\s+){0,3}?" + ROLE_NOUN + r"\b", re.I)
WIKILINK_RX = re.compile(r"\[\[([^\[\]|#]+)(?:#[^\[\]|]*)?(?:\|[^\[\]]*)?\]\]")

def strip_attached_roles(text, title):
    """Blank role nouns attached to a wikilink to another page (see ROLE_NOUN above)."""
    if not title: return text
    own = norm_title(title)
    cuts = []
    for lm in WIKILINK_RX.finditer(text):
        # another person: not the subject, not a namespaced page, no digits (events, sets, years)
        if norm_title(lm.group(1)) == own or ":" in lm.group(1) or re.search(r"\d", lm.group(1)): continue
        line_start = text.rfind("\n", 0, lm.start()) + 1
        bm = ROLE_BEFORE_LINK_RX.search(text, line_start, lm.start())
        if bm: cuts.append((bm.start(), bm.end()))
        line_end = text.find("\n", lm.end()); line_end = len(text) if line_end < 0 else line_end
        am = ROLE_AFTER_LINK_RX.match(text[lm.end():line_end])
        if am: cuts.append((lm.end(), lm.end() + am.end()))
    merged = []
    for a, b in sorted(cuts):
        if merged and a <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], b)
        else: merged.append([a, b])
    for a, b in reversed(merged):
        text = text[:a] + " " + text[b:]
    return text

def service_flags(text, title=None):
    # File captions can identify a role; the Service table belongs on the person's article.
    if title and title.split(":", 1)[0].strip().casefold() in {"file", "image"}: return []
    if not is_person_page(text): return []
    m = re.search(r"^==\s*Service\s*==\s*$(.*?)(?=^==[^=]|\Z)", text, re.M | re.S)
    svc = body(m.group(1)) + " " + (m.group(1) if m else "") if m else ""
    rest = text if not m else text[:m.start()] + text[m.end():]
    rest = strip_attached_roles(rest, title)
    # prose only: drop tables and the Squadron listing / Tournament Results sections
    prose = body(re.sub(r"^==\s*(?:Tournament Results|Retro League|Squadron listing)\s*==.*?(?=^==[^=]|\Z)", "", rest, flags=re.M | re.S | re.I))
    prose = unquote(re.sub(r"^=+.*?=+\s*$", "", prose, flags=re.M))
    out = []
    for name, rx in SERVICE_TERMS.items():
        for mm in re.finditer(rx, prose, re.I if name not in ("tournament director",) else 0):
            # someone else did it: a capitalised non-subject word right before "ran a"/"hosted" etc.
            if name in ("organizer", "host") and re.search(r"\b(?!He\b|She\b|They\b)[A-Z][a-z]+ $", prose[max(0, mm.start()-30):mm.start()]) and not (title and prose[max(0, mm.start()-30):mm.start()].split()[-1] in title.split()): continue
            # PC/volunteer: any existing Service row counts (orgchart-sourced pages)
            if m and name in ("volunteer", "Players Committee") and re.search(r"^\|(?![-}])", m.group(1), re.M): break
            ctx = " ".join(prose[max(0, mm.start()-50):mm.end()+50].split())
            if not m: out.append(f"SERVICE  '{mm.group(0)}' in prose but page has no == Service == table: …{ctx}…")
            elif not re.search(SERVICE_ACCEPT[name], m.group(1), re.I): out.append(f"SERVICE  '{mm.group(0)}' in prose has no matching Service row: …{ctx}…")
            break
    return out

# Card titles and link text are names, not the editor's voice (Chief, 2026-10-20): the banned-word
# check skips [[link text]], [url link titles] (templates such as {{CardLink|...}} are already
# stripped by body()) and printed card titles from card_title_map.json ("We Have A Prisoner",
# "Probably Not...", "Note The Drop" ...).
CARD_TITLE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "card_title_map.json")
_card_titles = None

def card_title_phrases():
    """Printed card titles (and each half of a combo card) that contain a banned word, longest first."""
    global _card_titles
    if _card_titles is None:
        try:
            with open(CARD_TITLE_FILE, encoding="utf-8") as fh:
                names = set(json.load(fh).values())
        except (OSError, ValueError) as e:
            print(f"style_lint: no card titles ({e}); card titles with a banned word will be flagged", file=sys.stderr)
            names = set()
        phrases = set()
        for n in names:
            n = n.replace("\u2022", "").replace("&amp;", "&")
            n = re.sub(r"\s*\([^()]*\)", "", n).strip()   # (V), (Dark), (AI), (Virtual Block 5) ...
            for part in [n] + [x.strip() for x in re.split(r" & | / ", n)]:
                if len(part.split()) >= 2 and any(re.search(rf"\b{re.escape(w.strip())}\b", part, re.I) for w in BANNED):
                    phrases.add(part)
        _card_titles = sorted(phrases, key=len, reverse=True)
    return _card_titles

# The page's own bold name and a decklist's title are names too (Chief, 2026-10-20): the lead's
# '''We'll Handle This''' on a deck page, any bold span equal to the page title, and the title on a
# decklist title line ('''Deck title:''' ... / Sheet deck title '''...''') are not scanned for "we".
DECK_TITLE_LINE = re.compile(r"^([*#:;\s]*'''\s*(?:deck|decklist|list)\s*(?:title|name)\s*:?\s*'''\s*:?)[^\n]*$", re.I | re.M)
DECK_TITLE_BOLD = re.compile(r"(\b(?:deck|decklist|list)\s+(?:title|name)\s*:?\s*)'''(?:(?!''')[^\n])+'''", re.I)

def mask_page_name(t, title=None):
    """Blank the page's bold name in the lead, bold spans equal to the title, and decklist titles."""
    lead = re.split(r"^==", t, maxsplit=1, flags=re.M)[0]
    m = re.search(r"^'''((?:(?!''')[^\n])+)'''(?=[^\n]*\w)", lead, re.M)   # bold name opening the first prose line
    if m and (len(m.group(1).split()) >= 2 or (title and m.group(1).strip() == title.strip())):
        t = t[:m.start()] + " " + t[m.end():]
    if title:
        t = re.sub(r"'''\s*" + re.escape(title.strip()) + r"\s*'''", " ", t)
    t = DECK_TITLE_LINE.sub(r"\1 ", t)
    t = DECK_TITLE_BOLD.sub(r"\1 ", t)
    return t

def mask_names(t, title=None):
    """Blank out link text, card titles and the page's own name so the banned-word scan does not read them."""
    t = mask_page_name(t, title)
    t = re.sub(r"\[\[(?!\s*(?:File|Image|Category)\s*:)[^\[\]]*\]\]", " ", t, flags=re.I)
    t = re.sub(r"\[(?:https?:)?//[^\s\]]+\s[^\]]*\]", " ", t, flags=re.I)
    t = t.replace("&amp;", "&").replace("\u2022", "")
    for ph in card_title_phrases():
        if ph in t:
            t = re.sub(rf"(?<![\w'])(?:{re.escape(ph)})(?![\w'])", " ", t)
    return t

# Transcript pages (Chief, 2026-10-20): quoted speech is the speaker's words, not the editor's voice.
# A page is a transcript when its title ends in "(transcript)" (or a "/Transcript" subpage) or it is in
# Category:Transcripts; on such pages each speaker turn ('''[00:10] Henry Dunn:''' ... or '''Interviewer:''' ...)
# is skipped by the banned-word check. The page's own prose is still checked.
TRANSCRIPT_TITLE_RX = re.compile(r"\(\s*transcripts?\s*\)\s*$|/\s*transcripts?\s*$", re.I)
TRANSCRIPT_CATEGORIES = {"transcripts", "interview transcripts"}
SPEECH_RX = re.compile(r"^[*:#]*[ \t]*'''[ \t]*(?:\[\d{1,2}(?::\d{2}){1,2}\][ \t]*)?[^'\n:\[\]]{1,60}:[ \t]*'''.*$", re.M)

def is_transcript_page(title, text, cats=None):
    if title and TRANSCRIPT_TITLE_RX.search(title.strip()):
        return True
    have = page_categories(text) | {re.sub(r"^Category:", "", c, flags=re.I).strip().lower() for c in (cats or ())}
    return bool(have & TRANSCRIPT_CATEGORIES)

EDITORIAL_LABELS = {"note", "notes", "editor's note", "editors' note", "source", "sources", "summary", "context", "transcription"}

def mask_speech(text):
    """Blank each speaker turn (a line opening with a bold 'Speaker:' label, optionally timestamped).
    Editorial labels ('''Note:''', '''Source:''' ...) are the editor's voice and stay in."""
    def blank(m):
        label = re.sub(r"^[*:#\s]*'''\s*(?:\[[\d:]+\]\s*)?", "", m.group(0)).split(":", 1)[0].strip().lower()
        return m.group(0) if label in EDITORIAL_LABELS else " "
    return SPEECH_RX.sub(blank, text)

# Talk pages (Chief, 2026-10-20): other editors' signed comments are their own words, so the banned-word,
# hedge checks skip them. A comment is the block of lines that ends with a signature
# line ([[User:X|...]] followed by a "HH:MM, D Month YYYY (UTC)" timestamp) and starts after the previous
# signature line or level-2 (== ==) heading; sub-headings (=== ===) inside it belong to the comment.
# A block counts as the bot's own when any signer on its signature line is Comlink Cursor, or when it
# is signed with an unexpanded ~~~~ (a draft the bot is about to save).
TALK_TITLE_RX = re.compile(r"^\s*(?:(?:User|SWCCG[ _]Wiki|Project|File|Image|MediaWiki|Template|Help|Category)[ _])?talk\s*:", re.I)
BOT_ACCOUNTS = {"comlink cursor"}
SIG_USER_RX = re.compile(r"\[\[\s*User\s*:\s*([^|\]]+)", re.I)
SIG_TIME_RX = re.compile(r"\d{1,2}:\d{2},\s*\d{1,2}\s+[A-Z][a-z]+\s+\d{4}\s*\(UTC\)")
LEVEL2_RX = re.compile(r"^==[^=].*?[^=]==\s*$")

def is_talk_page(title):
    return bool(title and TALK_TITLE_RX.match(title))

def signers(line):
    """Accounts signing this line (a User link before a timestamp), '~~~~' for an unexpanded signature."""
    out = set()
    if "~~~~" in line: out.add("~~~~")
    for m in SIG_USER_RX.finditer(line):
        if SIG_TIME_RX.search(line, m.end()):
            out.add(re.sub(r"[\s_]+", " ", m.group(1)).strip().lower())
    return out

def mask_foreign_comments(text):
    """Blank signed comments whose signers are all accounts other than the bot (line count kept)."""
    lines = text.split("\n")
    start = 0
    for i, line in enumerate(lines):
        if LEVEL2_RX.match(line):
            start = i + 1
            continue
        who = signers(line)
        if not who: continue
        if not (who & (BOT_ACCOUNTS | {"~~~~"})):
            for j in range(start, i + 1):
                lines[j] = ""
        start = i + 1
    return "\n".join(lines)

# Sentences about the wiki's own method that bots repeated on hundreds of pages (swccg-guild/work#1754).
METHOD = [r"so it is its own version", r"is a version of its own", r"listed as its own version", r"versions? rulings?\b",
          r"nothing else is edited", r"pixels unchanged", r"uploaded unchanged", r"slip cut unchanged",
          r"Each version below is", r"The image here is", r"wiki's existing image", r"slip-and-composite",
          r"It is known from [^.\n]*report", r"Results below come from", r"Players' own reports from this event",
          r"according to [^.\n]{3,60}'s tournament report", r"Each line is one card:", r"the wiki keeps the other record",
          r"Quantities are as printed on the source page", r"Lines the transcription could not identify"]

def method_flags(text):
    """METHOD: a sentence that explains how the wiki was made instead of stating a fact."""
    t = re.sub(r"<!--.*?-->|<ref[^>/]*>.*?</ref>|<blockquote>.*?</blockquote>", "", text, flags=re.S).split("== Original post")[0]
    out = []
    for p in METHOD:
        for m in re.finditer(p, t):
            out.append("METHOD   " + " ".join(t[max(0, m.start()-40):m.end()+40].split()))
    return out

def photographer_flags(text, title):
    """A blank Photographer line is not allowed. Omit the field when unknown."""
    if not title or not norm_title(title).startswith("file:"):
        return []
    flags = []
    for line in text.splitlines():
        if line.strip() == "* '''Photographer:'''":
            flags.append("PHOTO  blank Photographer line; omit the field when the photographer is unknown")
    return flags


def lint(text, title=None, cats=None):
    flags = []
    for h in own_headings(text):
        hl = h.strip().lower()
        if hl == "sources" and allows_sources(text, cats): continue
        if hl == "sources":
            flags.append("HEADING  'Sources' is only for deck, event, card and set-table pages; cite sources as <ref> in References "
                         "(Preserved copy inside each ref) and keep further reading in External links")
            continue
        if hl in BAD_HEADINGS: flags.append(f"HEADING  '{h}' is not allowed")
    for c in captions(text):
        plain = plain_caption(c)
        n = len(plain.split())
        if n > MAX_CAPTION: flags.append(f"CAPTION  {n} words (> {MAX_CAPTION}): {plain[:90]}")
        description = caption_description_text(c)
        for wd in CAPTION_WORDS:
            if re.search(rf"\b{wd}\b", description, re.I): flags.append(f"CAPTION  describes image ('{wd}'): {plain[:90]}")
    b = body(text)
    own = mask_speech(text) if is_transcript_page(title, text, cats) else text   # transcripts: skip speech
    talk = is_talk_page(title)
    if talk: own = mask_foreign_comments(own)                                   # Talk: skip others' comments
    scan = unquote(re.sub(r"^=+.*?=+\s*$", "", body(mask_names(own, title)), flags=re.M))
    # The canonical editorial guide names these terms to define its rules.
    # All privacy, citation, heading and other checks still run normally.
    banned_words = () if title == "SWCCG Wiki:Style guide" else BANNED
    for wd in banned_words:
        if wd.strip() in ("this page", "we") and is_list_page(title, text): continue
        for m in re.finditer(rf"\b{re.escape(wd.strip())}\b", scan, re.I):
            ctx = " ".join(scan[max(0, m.start()-50):m.end()+50].split())
            flags.append(f"BANNED   '{wd.strip()}': …{ctx}…")
    flags += service_flags(text, title)
    flags += photographer_flags(text, title)
    if title != "SWCCG Wiki:Style guide" and not talk: flags += method_flags(text)
    if not archive_exempt(title): flags += archive_flags(text, talk=talk)
    flags += email_flags(text)
    flags += ref_flags(text)
    flags += empty_link_flags(text)
    return flags, words(b)

# ---------------------------------------------------------------- QUOTES (information only, #1382)
QUOTE_FIELDS = ("game_text", "lore")


def card_params(text):
    """Top-level {name: value} of the first {{Card ...}} in text (nested templates, links and
    <ref>/<nowiki> keep their pipes), or None when the page has no {{Card}}."""
    m = re.search(r"\{\{\s*Card\s*(?=[|\n}])", text)
    if not m:
        return None
    i, depth_t, depth_l, cur, params, n = m.end(), 1, 0, None, {}, len(text)

    def add(a, b):
        seg = text[a:b]
        if "=" in seg:
            k, v = seg.split("=", 1)
            if "\n" not in k and k.strip():
                params.setdefault(k.strip(), v.strip())

    while i < n:
        two = text[i:i + 2]
        if two == "{{":
            depth_t += 1; i += 2; continue
        if two == "}}":
            depth_t -= 1
            if depth_t == 0:
                if cur is not None:
                    add(cur, i)
                return params
            i += 2; continue
        if text[i] == "<":
            mt = re.match(r"<(ref|nowiki|pre|gallery|math|poem)\b[^>]*?(/?)>", text[i:i + 300], re.I)
            if mt:
                if mt.group(2) == "/":
                    i += mt.end(); continue
                close = text.lower().find("</%s>" % mt.group(1).lower(), i + mt.end())
                if close > 0:
                    i = close + len(mt.group(1)) + 3; continue
            if text.startswith("<!--", i):
                close = text.find("-->", i + 4)
                if close > 0:
                    i = close + 3; continue
        if two == "[[":
            depth_l += 1; i += 2; continue
        if two == "]]" and depth_l:
            depth_l -= 1; i += 2; continue
        if text[i] == "|" and depth_t == 1 and depth_l == 0:
            if cur is not None:
                add(cur, i)
            cur = i + 1
        i += 1
    return None


def straight_quote_fields(v):
    """Fields a card page records as printing straight marks (|straight_quotes=): "yes" = game_text and
    lore, otherwise a comma/space list of game_text, lore. tools/errgen/errgen.py reads it the same way."""
    v = re.sub(r"<!--.*?-->", "", v or "", flags=re.S).strip().lower()
    if v in ("yes", "y", "1", "true", "all", "both"):
        return set(QUOTE_FIELDS)
    return {w for w in re.split(r"[\s,;]+", v) if w in QUOTE_FIELDS}


def printed_marks_text(v):
    """The printed characters of a card text value, with the wiki markup that uses ' or " removed."""
    from wiki_cardlink import strip_wiki_quotes
    import html as _html
    t = re.sub(r"<!--.*?-->", " ", v or "", flags=re.S)
    t = re.sub(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", " ", t, flags=re.S | re.I)
    for _ in range(4):
        t = re.sub(r"\{\{[^{}]*\}\}", " ", t)
    t = re.sub(r"\[\[[^|\]]*\|([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\s([^\]]*)\]", r"\1", t)
    t = strip_wiki_quotes(t)  # italic/bold runs and <nowiki/>; <nowiki>...</nowiki> text is kept as written
    t = re.sub(r"</?[A-Za-z][^<>]*>", " ", t)  # tags and their attributes (style="...")
    return _html.unescape(t)


def quote_info(text, title=None):
    """QUOTES lines for straight ' and " in a card page's game text and lore (information only)."""
    if title and re.match(r"(?i)template\s*:", title):
        return []
    p = card_params(text)
    if not p:
        return []
    skip = straight_quote_fields(p.get("straight_quotes"))
    out = []
    for f in QUOTE_FIELDS:
        if f in skip or not p.get(f):
            continue
        t = printed_marks_text(p[f])
        hits = list(re.finditer(r"['\"]", t))
        if not hits:
            continue
        n1 = sum(1 for m in hits if m.group(0) == "'")
        kinds = ", ".join(x for x in ("%d '" % n1 if n1 else "", '%d "' % (len(hits) - n1) if len(hits) > n1 else "") if x)
        ctx = " | ".join(" ".join(t[max(0, m.start() - 25):m.end() + 25].split()) for m in hits[:3])
        out.append("QUOTES   %s: %d straight mark(s) (%s): …%s… Check the card: type the curly marks it prints "
                   "(’ ‘ “ ”), or if it prints straight ones add |straight_quotes=%s (information only)"
                   % (f, len(hits), kinds, ctx, f))
    return out


def fetch_categories(title):
    q = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "categories", "cllimit": "max",
                                "format": "json", "formatversion": 2})
    req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "swccg-style-lint/1.0"})
    try:
        p = json.load(urllib.request.urlopen(req, timeout=60))["query"]["pages"][0]
    except Exception:  # noqa: BLE001 - categories are a bonus; wikitext categories still count
        return set()
    return {c["title"] for c in p.get("categories", [])}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target"); ap.add_argument("--title")
    ap.add_argument("--publication-manifest", type=Path)
    ap.add_argument("--approved-manifest-sha256")
    ap.add_argument("--report-json", type=Path)
    a = ap.parse_args()
    if bool(a.publication_manifest) != bool(a.approved_manifest_sha256):
        ap.error("publication manifest and its explicitly approved SHA-256 are required together")
    if a.publication_manifest and os.path.isfile(a.target) and not a.title:
        ap.error("a local publication draft requires its exact --title")
    if a.publication_manifest and not os.path.isfile(a.target) and a.title:
        ap.error("a live publication target supplies its own title; omit --title")
    prev = None
    revision_id = None
    if os.path.isfile(a.target):
        text = Path(a.target).read_bytes().decode("utf-8")
        if a.title:
            r = fetch(a.title, 1); prev = r[0][1] if r else None
    else:
        r = fetch(a.target, 2)
        if not r: sys.exit(f"no such page: {a.target}")
        text = r[0][1]; prev = r[1][1] if len(r) > 1 else None
        revision_id = r[0][0]
    title = a.title or (None if os.path.isfile(a.target) else a.target)
    cats = fetch_categories(title) if title else None
    flags, n = lint(text, title, cats)
    for f in flags: print(f)
    info = quote_info(text, title)  # information only: not a flag, no effect on the exit code
    for f in info: print(f)
    if re.search(r"\[\[Category:Decklists\]\]|^== Decklist ==", text, re.M):
        try:   # decklist "Outside the deck" checks (work#1487): warnings only, never counted as flags
            from decklist_lint import lint_decklist
            for w in lint_decklist(text, title or ""): print("WARN     DECKLIST " + w)
        except Exception as e:  # noqa: BLE001 - the decklist check is advisory
            print(f"WARN     DECKLIST check skipped: {e}")
    if prev is not None:
        pn = lint(prev, title, cats)[1]; print(f"WORDS    body {n} (previous {pn}, {n-pn:+d})")
    else: print(f"WORDS    body {n}")
    print(f"{len(flags)} flag(s)")
    if a.publication_manifest:
        from publication_gate import publication_report
        sources = {clean_url(raw) for _, unit in cited_units(text) for raw in URL_RX.findall(unit)
                   if not SKIP_URL_RX.match(clean_url(raw))} if not archive_exempt(title) else set()
        report = publication_report(text, title, flags, sources, a.publication_manifest,
                                    a.approved_manifest_sha256, revision_id)
        if info:
            report["info"] = info
        if a.report_json:
            a.report_json.write_text(json.dumps(report, indent=2), encoding="utf8")
        print("PUBLICATION " + json.dumps(report, sort_keys=True))
        sys.exit(0 if report["publication_eligible"] else 1)
    if a.report_json:
        a.report_json.write_text(json.dumps({"raw_flags": flags, "strict_lint_pass": not flags, "info": info}, indent=2),
                                 encoding="utf8")
    sys.exit(1 if flags else 0)

if __name__ == "__main__": main()
