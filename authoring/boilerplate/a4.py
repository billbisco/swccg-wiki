"""Story #1754, decklist pages: plain wording for bot-written notes.
transform(title, text) -> text. Pure, idempotent, no I/O.
Never touches: Original post, Strategy, Introduction, Summary sections, tables, templates, headings, comments, refs."""
import re

WIKI_H = {'Deck info', 'Decklist', 'Notes', 'About the list', 'Scan', 'See also', 'Sources', 'References', 'Transcription notes',
          'Defensive Shields', 'Known cards', 'Results', 'Day 3 changes', 'Changes from Day 1', 'Original post',
          'Strategy', 'Introduction', 'Summary', 'Later version'}
QUOTED = {'Original post', 'Strategy', 'Introduction', 'Summary'}
MON = 'January February March April May June July August September October November December'.split()


def _date(m):
    return f"{int(m[3])} {MON[int(m[2]) - 1]} {m[1]}"


def _n(k, one, many):
    return one if k == '1' else many


def _partial(s):
    """Trandosite lists: "Partial list: the Trandosite page totals 61 cards, not 60; 3 entries are left unlinked ..." """
    m = re.fullmatch(r"''Partial list: (?:the Trandosite page totals (\d+) cards, not 60)?(?:; )?"
                     r"(?:(\d+) entr(?:y is|ies are) left unlinked because no matching Decipher card page was found)?\. "
                     r"Quantities are as printed on the source page\.''", s)
    if not m or not (m[1] or m[2]):
        return s
    k = m[2] and ('One entry' if m[2] == '1' else m[2] + ' entries')
    v = m[2] and _n(m[2], 'does', 'do')
    if m[1] and m[2]:
        r = f"The list on Trandosite has {m[1]} cards, not 60. {k} on it {v} not match the title of a Decipher card."
    elif m[1]:
        r = f"The list on Trandosite has {m[1]} cards, not 60."
    else:
        r = f"{k} on the published list {v} not match the title of a Decipher card."
    return "''" + r + "''"


def _also(m):
    many = re.search(r", \d+x ", m[1])
    return (f"The post also lists {m[1]}, which {'match' if many else 'matches'} no known card; "
            f"{'they count' if many else 'it counts'} toward the published total.")


def _posted(s):
    """'Posted A dested B; 'C' D' -> 'The post writes A for B; 'C' for D'"""
    parts = re.split(r"(; |(?<!Incon)(?<!Maj)(?<!Dr)(?<!Lt)(?<!cann)(?<!Mob)(?<!No)\. (?=[A-Z']))", s)
    on = False
    for i in range(0, len(parts), 2):
        p = parts[i]
        if re.match(r"Posted ", p) and ' dested ' in p:
            on = True
            p = re.sub(r'^Posted ', 'The post writes ' , p)
            p = p.replace(' dested ', ' for ', 1)
        elif on and i and parts[i - 1] == '; ':
            if ' dested ' in p:
                p = p.replace(' dested ', ' for ', 1)
            elif p.startswith("'"):
                p = re.sub(r"^('.+?')( x\d+)? (?=[A-Z0-9]|the |[a-z]+-)(?!for )", lambda m: m[1] + (m[2] or '') + ' for ', p, count=1)
        elif i and parts[i - 1] != '; ':
            on = False
        parts[i] = p
    return ''.join(parts)


def _line(s):
    o = s
    if 'Partial list:' in s:
        s = _partial(s)
    s = s.replace("Lines the transcription could not identify are printed as written under '''Not identified'''.",
                  "Lines on the sheet that could not be matched to a card are listed as written under '''Not identified'''.")
    s = re.sub(r"The post also lists (.+), which matches no known card; it is shown as posted and counted in the published total\.",
               _also, s)
    s = re.sub(r"(posted as Defensive Shields outside the 60(?: \(plus unnamed others\))?\.) They do not count toward the 60\.", r'\1', s)
    # ISO dates in the lead credit
    s = re.sub(r"(as posted on DeckTech by .{3,80}?) \((\d{4})-(\d\d)-(\d\d)\)\.",
               lambda m: f"{m[1]} on {int(m[4])} {MON[int(m[3]) - 1]} {m[2]}.", s)
    # results that were slotted into "after finishing ..."
    s = re.sub(r"after finishing (\d+[–-]\d+) record( \([^)]*\))? at", r"after going \1\2 at", s)
    s = re.sub(r"after finishing Undefeated at", "after finishing undefeated at", s)
    s = re.sub(r", finishing Top (\d+);", r", finishing in the top \1;", s)
    s = re.sub(r"^Posted ('.+?') outside the 60; all ten are named\.", r"The post lists \1 outside the 60; all ten are named.", s)
    s = re.sub(r"^('[^;]+')(?: in the starting cards)?; (?:no shields|none) named\.$", r"The post says \1 and names no shields.", s)
    if not re.search(r"\b[Dd]est|had been linked|Original-era|ovs_pick|[Tt]he draft|Qty \d", s):
        return s
    # shields: "none are dested"
    s = re.sub(r"(without naming them); none are dested\.", r'\1.', s)
    s = re.sub(r"(but lists no Defensive Shields); none are dested\.", r'\1.', s)
    s = re.sub(r"none (?:are|is) named, so none are dested\.", 'none are named.', s)
    s = re.sub(r"\bdested (outside the (?:60|deck|59))", r'listed \1', s)
    s = re.sub(r"\bdested as posted\b", 'listed as posted', s)
    s = re.sub(r"\bDested as posted\b", 'Listed as posted', s)
    s = re.sub(r"\bdested by number to\b", 'matched by number to', s)
    s = re.sub(r"\bdested by number \(", 'matched by number (', s)
    s = re.sub(r"^\* Qty (\d+) as published \(no section counts(?: are)? given\)\.", r"* The published list has \1 cards.", s)
    s = re.sub(r"^\* Qty (\d+) as published \(the (?:section )?(headers|counts|section counts) also (?:total|add to) \d+\)\.", r"* The published list has \1 cards, and its section counts add up to the same number.", s)
    s = re.sub(r"^\* Qty (\d+) as published\b", r"* The published list has \1 cards", s)
    s = re.sub(r"^\* Qty (\d+): ", r"* The list has \1 cards: ", s)
    # wiki working history
    s = re.sub(r" ?\((?:the|The) draft (?:had|read)[^()]*\)", '', s)
    s = re.sub(r"; the draft had [^;()]*?(?=[;.)])", '', s)
    s = re.sub(r"(?:(?<=^\* )|(?<=[.;)] ))The draft (?:parser )?(?:had )?(?:dropped|read|added|split|counted) (?:[^.]|\.(?! [A-Z']|$))*\.? ?", '', s)
    if s.startswith('* '):
        s = '* ' + _posted(s[2:])
    s = s.replace(' for to the ', ' for the ').replace(' dested to the Dagobah sites', ' are the Dagobah sites')
    s = re.sub(r"(?<=[^;]) dested (?=the |[A-Z0-9])", ' is ', s) if not s.startswith('* The post writes') else s
    # set lists that repeat the card links above them, and the log of link corrections
    if re.match(r"\* Original-era printing corrected: |\* The posted .* had been linked to .*; the row now links the posted card\.$", s):
        return ''
    if re.match(r"\* Original-era \(V\)", s):
        k = re.findall(r"((?:[A-Z][^.;:()]*?|Ability, Ability, Ability and Stop Motion) (?:is unmarked|are unmarked|unmarked)[^.]*\.)", s)
        p = re.search(r"(?<=\)\. )(?:Posted|The post writes) '.*$", s)
        if p:
            return '* ' + _posted(p[0])
        return '* ' + ' '.join(re.sub(r"unmarked(?:, so printed|: the printed cards?| \(printed\)|, so it is the printed card)", lambda m: 'not marked (V)', x).replace(' not marked', ' is not marked' if ' is ' not in x and ' are ' not in x else ' not marked') for x in k) if k else ''
    return s.rstrip() if s != o else o


def _known(t):
    """Decks known only from a tournament report: move the count into the lead, drop the bot-made Introduction."""
    m = re.search(r"\n== Introduction ==\n\nThe tournament reports name (\d+) cards?\.\n\n", t)
    if not m:
        return t
    t = t.replace(m[0], '\n', 1)
    head, rest = t.split('== Deck info ==', 1)
    head = head.rstrip('\n').replace(' constructed list [[', ' deck [[', 1)
    k = 'one card' if m[1] == '1' else m[1] + ' cards'
    return (head + f" Only {k} of it {_n(m[1], 'is', 'are')} known, from the tournament reports.\n\n== Deck info ==" + rest)


def transform(title, text):
    if '== Deck info ==' not in text:
        return text
    lines = text.split('\n')
    out = []
    quoted = table = comment = False
    for l in lines:
        h = re.match(r'^==\s*([^=].*?)\s*==\s*$', l)
        if h and h[1] in WIKI_H:
            quoted = h[1] in QUOTED
        if l.startswith('{|'):
            table = True
        if '<!--' in l and '-->' not in l:
            comment = True
        skip = (quoted or table or comment or h or l.startswith(('|', '!', '=', '{{', '<', '[[Category', "* '''", '* [http', '* {{CardLink')))
        if l.startswith('|}'):
            table = False
        if '-->' in l:
            comment = False
        if skip or not l.strip():
            out.append(l)
            continue
        n = _line(l)
        if n.strip() in ('', '*') and l.strip() not in ('', '*'):
            continue
        out.append(n)
    text = '\n'.join(out)
    if 'Listing-only entry' in text:
        text = re.sub(r'== Notes ==\n\n\* Listing-only entry:.*\n\n?', '', text)
    text = re.sub(r'(?m)^== (?:Notes|About the list) ==\n\s*(?===|\[\[Category|\{\{#if)', '', text)
    # 'Notes' is not an allowed heading
    text = re.sub(r'(?m)^== Notes ==\s*$', '== About the list ==\n', text)
    return _known(text)
