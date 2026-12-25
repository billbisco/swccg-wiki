"""People pages (work #1754): rule-based boilerplate cleanup. transform(title, text) -> text; pure and idempotent."""
import re
import unicodedata

REFS = r'(?:<ref(?:\s[^<>]*?)?/>|<ref(?:\s[^<>/]*?(?:"[^"]*"[^<>/]*?)?)?>(?:(?!</ref>).)*?</ref>)'
TR = '(' + REFS + '*)'
REFHEAD = "{{#if:1|<nowiki />\n<h2>References</h2>\n<references />}}"
NUM = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten']
MONTHS = 'January February March April May June July August September October November December'.split()
GPN = '[[Game Players Network]]'
PCV = '[[Players Committee]] [[Virtual cards]]'


def nr(t):
    return re.sub(r'<ref[^<>]*?/>|<ref[^>]*>.*?</ref>', '', t, flags=re.S)


def plainascii(t):
    return unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().lower()


def num(n):
    return NUM[n] if n < len(NUM) else str(n)


def ordinal(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def join(xs):
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]


def protected(title, text):
    """Minimal pages kept at their owners' request: never touched."""
    lead = nr(re.split(r'\n==', text)[0])
    return bool(re.search(r'has played SWCCG tournaments since', lead))


# ---------------------------------------------------------------- helpers for cutting a sentence that carries refs
def _name(r):
    m = re.match(r'<ref\s+name\s*=\s*"?([^">/]+?)"?\s*/?>', r)
    return m.group(1) if m else None


def cut(t, pattern, log=None, tag=''):
    """Remove a sentence (regex) and move the refs behind it to the end of the text before it."""
    rx = re.compile(r'([ \t]*)(?:' + pattern + r')' + TR, re.S)
    pos = 0
    while True:
        m = rx.search(t, pos)
        if not m:
            return t
        refs = re.findall(REFS, m.group(m.lastindex), re.S)
        before, after = t[:m.start()], t[m.end():]
        tail = re.search(TR + r'$', before, re.S).group(1)
        have = {_name(r) for r in re.findall(REFS, tail, re.S)} - {None}
        rest = before + after
        keep = ''
        ok = True
        for r in refs:
            n = _name(r)
            if n in have:
                if r.endswith('/>') and r.startswith('<ref') and '</ref>' not in r:
                    continue
                ok = False   # definition behind a reuse of the same name: leave alone
            elif before.rstrip(' ')[-1:] in ('', '\n', '}', '='):
                if '</ref>' in r or not n or ('name="%s"' % n) not in rest:
                    ok = False
            else:
                keep += r
        if not ok:
            pos = m.end()
            continue
        if log is not None:
            log[tag or pattern[:30]] += 1
        if before.endswith('\n') or not before:
            after = after.lstrip(' ')
        t = before + keep + after
        pos = len(before + keep)


def split_secs(t):
    return re.split(r'(?<=\n)(?===[^=])', t)


def sec_index(secs, name):
    for i, s in enumerate(secs):
        if re.match(r'==\s*' + name + r'\s*==', s):
            return i
    return None


def see_also_link(t, link_title, link):
    """Point the plain Card Credits entry in See also at the person's own entry, or add one."""
    if re.search(r'^\*[^\n]*' + re.escape('[[' + link_title + '#'), t, re.M) and link in t.split('== See also ==')[-1]:
        return t
    secs = split_secs(t)
    i = sec_index(secs, 'See also')
    if i is not None:
        s = secs[i]
        if link in s:
            return t
        if '[[' + link_title + ']]' in s:
            secs[i] = s.replace('[[' + link_title + ']]', link, 1)
        else:
            body = s.split('\n')
            last = max([k for k, l in enumerate(body) if l.startswith('*')] or [0])
            body.insert(last + 1, '* ' + link)
            secs[i] = '\n'.join(body)
        return ''.join(secs)
    m = re.search(r'\n(?=== ?(?:External links|Sources|References) ?==|\{\{#if:1\||<references|\[\[Category:)', t)
    p = m.start() + 1 if m else len(t)
    return t[:p].rstrip('\n') + '\n\n== See also ==\n* ' + link + '\n\n' + t[p:]


# ---------------------------------------------------------------- results table
def results(text):
    out = []
    m = re.search(r'(?:^|\n)== ?Tournament Results ?==\n(.*?)(?=\n==[^=]|\Z)', text, re.S)
    if not m or '! Date !! Event !! Format !! Finish' not in m.group(1):
        return out
    for r in re.split(r'\n\|-[^\n]*', m.group(1))[1:]:
        r = r.strip()
        if not r.startswith('|') or r.startswith('|}'):
            continue
        cs = [x.strip() for x in re.split(r'\|\||\n\|(?!\})', r[1:])]
        if len(cs) < 4:
            continue
        ev = nr(cs[1]).strip()
        e = re.fullmatch(r'\[\[([^\]|]+)(?:\|[^\]]*)?\]\](?: \(([^()]*)\))?', ev)
        y = re.findall(r'\b(?:19|20)\d\d\b', nr(cs[0]))
        if not e or not y:
            continue
        fin = nr(cs[3]).strip().strip("'")
        k = re.fullmatch(r'#?(\d{1,3})(?:st|nd|rd|th)?', fin) or re.match(r'(\d{1,3})(?:st|nd|rd|th)(?=$|, \d+ \([+−-]\d+\)|, \d+–\d+$| \(winner\)$)', fin)
        ref = [x for x in re.findall(REFS, cs[3], re.S)]
        rn = _name(ref[0]) if ref else None
        out.append(dict(ev=e.group(1), link=re.search(r'\[\[[^\]]+\]\]', ev).group(0), par=e.group(2), rank=int(k.group(1)) if k else None, year=y[-1], ref=rn))
    return out


def tier(ev):
    if re.search(r'World Championship(?!.*Consolation)', ev):
        return 0
    if re.search(r'National|Continental|European Champ|Match Play|GEMPC|Online Championship', ev):
        return 1
    if re.search(r'Grand|Open|Regional|State|Provincial|DPC|Major|Classic|Cup|Championship', ev):
        return 2
    return 3


def place(r, year=True):
    """'finished 3rd at the [[Event]]' for one row, or None when the row's part of the event is unclear."""
    p, ev = r['par'], r['ev']
    if not re.match(r'(?:19|20)\d\d |(?:%s) \d{4} ' % '|'.join(MONTHS), ev) or re.search(r'Consolation|League|Series|Wild Card|Team', ev) or r['link'].count('|') and not re.search(r'\|[^\]]*\d{4}', r['link']):
        return None
    if p is None or re.fullmatch(r'Top \d+|Finals?', p):
        return f"finished {ordinal(r['rank'])} at the {r['link']}"
    if re.fullmatch(r'Day \d', p):
        return f"finished {ordinal(r['rank'])} on {p} of the {r['link']}"
    if 'Regional Championships' in ev and re.fullmatch(r"[A-Z][\w' ]+", p) and not re.search(r'Consol|Team|Day|Round', p):
        return f"finished {ordinal(r['rank'])} at the {re.sub(' Regionals?$', '', p)} event of the {r['link']}"
    return None


def best(rows, limit=16):
    c = []
    for r in rows:
        if r['rank'] and r['rank'] <= limit and place(r):
            c.append((r['rank'] * (1 + tier(r['ev'])) * (2 if (r['par'] or '').startswith('Day') else 1), -int(r['year']), r['ev'], r))
    c.sort(key=lambda x: x[:3])
    return c[0][3] if c else None


THE = r'(?=\[\[(?:(?:%s) )?(?:19|20)\d\d [^\]|]+(?:\]\]|\|(?:19|20)\d\d ))' % '|'.join(MONTHS)


def lead_rules(title, lead, text, log):
    # 1. "..., according to X's tournament report." The report and its writer are in the citation behind the sentence.
    defs = {}
    for m in re.finditer(r'<ref name="([^"]+)">(.*?)</ref>', text, re.S):
        defs[m.group(1)] = m.group(2)

    def rep(m):
        body = ' '.join(defs.get(_name(r), r) for r in re.findall(REFS, m.group(2), re.S))
        who = m.group(1).split()[-1]
        if plainascii(who) not in plainascii(body):
            return m.group(0)
        log['according to X report: cut'] += 1
        return '.' + m.group(2)
    lead = re.sub(r",? according to ((?:[A-Z][^\[\]\n<>.]*?|R\. Smith))'s? tournament report\." + TR, rep, lead, flags=re.S)

    def rep2(m):
        body = ' '.join(defs.get(_name(r), r) for r in re.findall(REFS, m.group(2), re.S))
        if plainascii(m.group(1).split()[-1]) not in plainascii(body):
            return m.group(0)
        log['according to X report: cut'] += 1
        return ','
    lead = re.sub(r", according to ([A-Z][^\[\]\n<>.,]*?)'s? tournament report,(?= (?:and )[^\n.<]*(?:\.(?! )[^\n.<]*)*\." + TR + ')', rep2, lead, flags=re.S)
    # 2. scores that the results table already holds
    if 'is a Star Wars CCG player who finished' in lead:
        def sc(m):
            if (m.group(1) + m.group(2)) in text.replace(lead, ''):
                log['score in lead: cut (in table)'] += 1
                return m.group(1) + ' at '
            return m.group(0)
        lead = re.sub(r'(?<=who finished )(\d+(?:st|nd|rd|th))((?:, (?:\d+ \([+−-]\d+\)|\d+–\d+|\d+-\d+))+(?: after six games)?) at ', sc, lead)
    n0 = lead
    lead = re.sub(r'\b((?:played|finished [\w ()]+?)) at ' + THE, r'\1 at the ', lead)
    if lead != n0:
        log['article: at the [[event]]'] += 1
    # 3. DecipherCon 1999 stubs: two sentences into one
    n0 = lead
    lead = re.sub(r"(?<=''') is a Star Wars CCG player\. They finished (\d+\w\w) in \[\[(DecipherCon 1999 [^\]|]+)\]\] at \[\[DecipherCon 1999\]\]" + TR + r'\.?', lambda m: f" is a Star Wars CCG player who finished {m[1]} in the [[{m[2]}|{m[2].replace('DecipherCon 1999 ', '')}]] event at [[DecipherCon 1999]].{m[3]}", lead, flags=re.S)
    lead = re.sub(r"(?<=''') is a Star Wars CCG player\. They finished (\d+\w\w) in the Wild Card at the \[\[1999 Decipher World Championship\]\]" + TR + r'\.?', lambda m: f" is a Star Wars CCG player who finished {m[1]} in the Wild Card at the [[1999 Decipher World Championship]].{m[2]}", lead, flags=re.S)
    if lead != n0:
        log['DecipherCon 1999 stub: one sentence'] += 1
    # 4. "played the [[A]], [[B]]."
    n0 = lead
    lead = re.sub(r"(''' played) the (\[\[(?:19|20)\d\d [^\]]+\]\](?:, \[\[(?:19|20)\d\d [^\]]+\]\])+)\.", lambda m: m[1] + ' ' + join(['the ' + x for x in re.findall(r'\[\[[^\]]+\]\]', m[2])]) + '.', lead)
    if lead != n0:
        log['list of events: joined with and'] += 1
    # 5. bold places, hash places, bracket notes
    n0 = lead
    lead = re.sub(r"(?:(?<=finished )|(?<= and )|(?<=, ))'''#?(\d+)(?:st|nd|rd|th)?'''(?= (?:at|in) )", lambda m: ordinal(m[1]), lead)

    def lost(m):
        a = re.sub(r' \((?:Top 8|Round 1)\)', '', m[1])
        a = 'lost in the ' + {'play-in': 'play-in round'}.get(a, a[0].lower() + a[1:])
        return f' ({a}; seed {m[2]})'
    lead = re.sub(r' \([Ll]ost (Round of \d+|play-in \(Round 1\)|Quarterfinals \(Top 8\)|Quarterfinals|Semifinals|Finals); Challonge seed (\d+)\)', lost, lead)
    if lead != n0:
        log['bold #N place: plain ordinal'] += 1
    # 8. "played in 2025 Players Committee constructed events"
    m = re.search(r'played in 2025 Players Committee constructed events\.' + TR, lead, re.S)
    if m:
        for ev in ('2025 Regional Championships', '2025 Morristown Melee', '2025 Las Vegas Grand Prix'):
            if (ev in m[1] or ev.replace('2025 ', '') in m[1]) and f'[[{ev}]]' in text:
                lead = lead.replace('played in 2025 Players Committee constructed events.', f'played the [[{ev}]].')
                log['2025 constructed events: event named'] += 1
                break
    n1 = lead
    lead = re.sub(r"(''' (?:\([^)]*\) )?)played constructed lists at (?:the )?(\[\[[^\]]+\]\]) \((Day \d)\)\.", r'\1played \3 of the \2.', lead)
    if lead != n1:
        log['played constructed lists at X (Day N): plain'] += 1
    # 6. leads that name no event or only take part in one: add the best result from the page's own table
    rows = results(text)
    b = best(rows)
    n0 = lead
    m = re.search(r"''' played (?:Day \d of )?the (\[\[((?:19|20)\d\d [^\]|]+)\]\])( \(Day \d\))?\." + TR + r'(?=\s*$)', lead, re.S)
    if m and rows:
        same = [r for r in rows if r['ev'] == m[2] and r['rank'] and r['rank'] <= 16 and place(r)]
        if b and b['ev'] == m[2]:
            lead = lead[:m.start()] + "''' " + place(b) + '.' + m[4] + lead[m.end():]
        elif b:
            rf = f'<ref name="{b["ref"]}" />' if b['ref'] else ''
            lead = lead[:m.start()] + f"''' {place(b)}{rf} and {m[0][4:].split('[[')[0]}{m[1]}{m[3] or ''}.{m[4]}" + lead[m.end():]
    m = re.search(r"(''' (?:\([^)]*\) )?)is an? (\[\[Star Wars CCG\]\]|''Star Wars'' CCG|Star Wars CCG|Star Wars Customizable Card Game|competitive Star Wars CCG) player(?: documented from Players Committee tournament sources)?\." + TR + r'(?=\s*$)', lead, re.S)
    if m and rows:
        sw = m[2] if m[2].startswith('[[') else 'Star Wars CCG'
        if b:
            rf = f'<ref name="{b["ref"]}" />' if b['ref'] and b['ref'] not in m[3] else ''
            lead = lead[:m.start()] + f'{m[1]}is a {sw} player who {place(b)}.{m[3]}{rf}' + lead[m.end():]
        else:
            c = [r for r in rows if re.match(r'(?:19|20)\d\d ', r['ev']) and '|' not in r['link'] and not re.search('League|Series', r['ev'])]
            if c:
                r = min(c, key=lambda r: (tier(r['ev']), -int(r['year'])))
                lead = lead[:m.start()] + f"{m[1]}is a {sw} player who played the {r['link']}.{m[3]}" + lead[m.end():]
    m = re.search(r"''' is a Star Wars CCG player who (?:played|finished (\d+)\w\w) at (?:the )?\[\[([^\]|]+)[^\]]*\]\][^\n]*$", lead.rstrip(), re.S)
    if m and b and b['ev'] != m[2] and len(re.findall(r"\b(?:finished|played|won)\b", nr(lead))) == 1:
        old = int(m[1]) if m[1] else 999
        if b['rank'] < old:
            nm = re.findall(r"'''(.+?)'''", lead)[0]
            rf = f'<ref name="{b["ref"]}" />' if b['ref'] else ''
            lead = lead.rstrip() + f" {nm} also {place(b)}.{rf}" + lead[len(lead.rstrip()):]
    if lead != n0:
        log['lead: best result from the table added'] += 1
    if 'documented from Players Committee tournament sources' in lead:
        lead = re.sub(r'is a competitive Star Wars CCG player documented from Players Committee tournament sources', 'is a Star Wars CCG player', lead)
        log['documented from ... sources: cut'] += 1
    # 7. report writers
    m = re.search(r'is a Star Wars CCG player who wrote a tournament report for DeckTech\.', lead)
    if m:
        ev = re.findall(r'\(tournament report\)[^\]]*\]\] — (\[\[(?:(?:%s) )?(?:19|20)\d\d [^\]]+\]\])' % '|'.join(MONTHS), text)
        if len(ev) == 1:
            lead = lead.replace(m[0], f'is a Star Wars CCG player who wrote a tournament report on the {ev[0]} for DeckTech.')
            log['report writer: event named'] += 1
    return lead


# ---------------------------------------------------------------- "published constructed lists on ..."
def when(ds):
    """ds: list of (year, month or 0)"""
    ds = sorted(ds)
    a, z = ds[0], ds[-1]
    if a == z and a[1]:
        return f'in {MONTHS[a[1]-1]} {a[0]}'
    if a[0] == z[0]:
        return f'in {a[0]}'
    return f'in {a[0]} and {z[0]}' if len({d[0] for d in ds}) == 2 else f'from {a[0]} to {z[0]}'


def lists_rule(title, t, log):
    m = re.search(r"''' published constructed lists on (\[\[Game Players Network\]\]|Decipher Deck Designs)\.", t)
    if not m:
        return t
    site = m[1] if m[1].startswith('[[') else '[[Decipher deck designs|Decipher Deck Designs]]'
    if t.count('published constructed lists on') != 1:
        return t
    items = re.findall(r'^\* \[\[[^\]\n]+\]\][^\n]*$', re.split(r'\n== ?See also', t)[0], re.M)
    ds, side = [], set()
    for i in items:
        k = re.fullmatch(r"\* \[\[[^\]\n]+\]\] \((LS|DS), (?:(?:\d+ )?(%s) )?((?:19|20)\d\d)\)" % '|'.join(MONTHS), nr(i).strip())
        if not k:
            return t.replace(m[1], site, 1) if site != m[1] else t
        ds.append((int(k[3]), MONTHS.index(k[2]) + 1 if k[2] else 0))
        side.add(k[1])
    if not ds or 'wikitable' in re.split(r'\n== ?See also', t)[0]:
        return t.replace(m[1], site, 1) if site != m[1] else t
    n = len(ds)
    sd = {'LS': '[[Light Side]]', 'DS': '[[Dark Side]]'}[side.pop()] + ' ' if len(side) == 1 else ''
    log['published constructed lists: count, side, date'] += 1
    return t.replace(m[0], f"''' published {num(n) if n > 1 else 'a'} {sd}decklist{'s' if n > 1 else ''} on {site} {when(ds)}.", 1)


# ---------------------------------------------------------------- Retro League
def retro_rule(title, t, log):
    secs = split_secs(t)
    i = sec_index(secs, 'Retro League')
    if i is None:
        return t
    lead = secs[0]
    years, bestr = set(), None
    for y, ev, lab, pl in re.findall(r'^\| ?((?:19|20)\d\d) \|\| \[\[([^\]|]+)\|([^\]]+)\]\] \|\|[^\n]*?\|\| ?([^|\n]*)$', nr(secs[i]), re.M):
        years.add(int(y))
        k = re.fullmatch(r"'*#?(\d+)(?:st|nd|rd|th)?'*(?: \(tie\))?", pl.strip())
        if k and re.fullmatch(r'Event \d+', lab) and ev == f'{y} Retro League {lab}':
            c = (int(k[1]), -int(y), ev, lab, y)
            bestr = min(bestr, c) if bestr else c
    m = re.search(r"is a player in the \[\[Retro League\]\] on \[\[GEMP\]\]\." + TR + r'(?=\s*$)', lead, re.S)
    if m and years:
        ys = sorted(years)
        if len(ys) == 1:
            w = f'in {ys[0]}'
        elif ys[-1] - ys[0] == len(ys) - 1 and len(ys) > 2:
            w = f'from {ys[0]} to {ys[-1]}'
        else:
            w = 'in ' + join([str(y) for y in ys])
        s = f'played in the [[Retro League]] on [[GEMP]] {w}'
        if bestr and bestr[0] <= 16:
            s += f' and finished {ordinal(bestr[0])} in [[{bestr[2]}|{bestr[3]} of the {bestr[4]} season]]'
        secs[0] = lead[:m.start()] + s + '.' + m[1] + lead[m.end():]
        log['Retro League lead: seasons and best finish'] += 1
    # the section's own opening line repeats the heading, the lead and the table
    if re.search(r'\[\[Retro League\]\] on \[\[GEMP\]\]', secs[0]):
        n = re.sub(r"^(== ?Retro League ?==\n+)[^\n<]*? played in the \[\[Retro League\]\] on \[\[GEMP\]\]\.[ \t]*\n*", r'\1', secs[i])
        if n != secs[i]:
            secs[i] = n
            log['Retro League section: repeated sentence cut'] += 1
    return ''.join(secs)


# ---------------------------------------------------------------- Squadron Members
def squadron_rule(title, t, log):
    if '[[Squadron Members' not in t:
        return t
    t = cut(t, r"(?:The (?:published fan (?:Squadron )?table|fan site's Squadron Members table) marks (?:the (?:Squadron Member )?slot|him) Retired after Decipher's SWCCG run|(?:The|His)(?: Squadron)? slot (?:was|is) (?:later )?(?:marked |listed as )?[Rr]etired after Decipher's SWCCG run|After Decipher's SWCCG run, the slot was marked Retired|His slot was later marked Retired)\.", log, 'slot marked Retired: cut')
    n0 = t
    t = re.sub(r"(?:, whose slot|; the slot) was (?:later )?marked Retired(?: after Decipher's SWCCG run)?(?=\.)", '', t)
    if t != n0:
        log['slot marked Retired: cut'] += 1
    t = cut(t, r'Decipher recruited volunteer Squadron Members in the 1990s to promote SWCCG locally \(tournaments, demos, player support\)\.', log, 'Decipher recruited volunteer SMs: cut')
    t = cut(t, r'"FL" is printed on some slots in the surviving tables(?:; the tables do not spell out the abbreviation)?\.', log, 'FL is printed on some slots: cut')
    n0 = t
    t = re.sub(r"was a Decipher-era (\[\[Squadron Members\|Squadron Member\]\]), listed as ((?:Red|Gold|Rogue|Bravo) (?:\d+(?: FL)?|Leader)) from ", r"was a Decipher \1, \2, from ", t)
    if t != n0:
        log['Decipher-era, listed as: reworded'] += 1
    return t


# ---------------------------------------------------------------- printed card credits
CC = r'\[\[Card Credits#[^\]]+\]\]'
SET = r'\[\[Virtual (?:Set|Block) \d+\]\]'
IMG = 'image'
CON = 'original concept'


def table_rows(s):
    out = []
    for tb in re.findall(r'\{\| class="wikitable.*?\n\|\}', s, re.S):
        h = re.search(r'\n! ?(Card !![^\n]*)', tb)
        if not h:
            continue
        cols = [c.strip() for c in h[1].split('!!')]
        for l in re.findall(r'\n\| ([^\n]*\|\|[^\n]*)', tb):
            cs = [c.strip() for c in l.split('||')]
            if len(cs) == len(cols):
                d = dict(zip(cols, cs))
                y = nr(d.get('Year') or d.get('Released') or d.get('Set released') or '')
                d['y'] = re.sub(r'<.*?>', '', y).strip()
                d['credit'] = nr(cs[-1])
                out.append(d)
    return out


def cred_para(title, p, rows, log):
    """One paragraph (lead or section prose) about printed credits."""
    n0 = p
    quotes = ' '.join(r['credit'] for r in rows)
    plain = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', quotes)
    # counts in words, one phrasing
    def cnt(m):
        n = int(m[1]) if m[1].isdigit() else NUM.index(m[1])
        return n
    N = r'(\d+|' + '|'.join(NUM[1:]) + ')'
    VC = r'(?:\[\[Virtual cards\|Virtual card\]\]s?|\[\[Virtual cards\]\])'
    def say(kind, n):
        return f"is credited with the {kind} {'on' if kind == IMG else 'of'} {num(n)} [[Players Committee]] [[Virtual cards|Virtual card]]{'s' if n != 1 else ''}"
    p = re.sub(r'is credited on ' + N + r' \[\[Players Committee\]\] ' + VC + r' as the source of the card image', lambda m: say(IMG, cnt(m)), p)
    p = re.sub(r'is credited on ' + N + r' \[\[Players Committee\]\] ' + VC + r' as the originator of the card idea \("Original concept by …"\)', lambda m: say(CON, cnt(m)), p)
    p = re.sub(r'is credited on \[\[Players Committee\]\] ' + VC + r' (?:for|with) the (image on|original concept of) ' + N + r' cards?', lambda m: say(IMG if m[1] == 'image on' else CON, int(m[2]) if m[2].isdigit() else NUM.index(m[2])), p)
    p = re.sub(r'is credited (?:for|with) the (image on|original concept of) ' + N + r' Players Committee ' + VC, lambda m: say(IMG if m[1] == 'image on' else CON, int(m[2]) if m[2].isdigit() else NUM.index(m[2])), p)
    def lines(m):
        n = int(m[1])
        k = re.fullmatch(r'(\d+) (image|original concept) credits?', m[3])
        if k and int(k[1]) == n:
            return f'{m[2]} {say(k[2], n)}.'
        return f"{num(n).capitalize()} [[Players Committee]] [[Virtual cards|Virtual card]]{'s' if n != 1 else ''} credit{'s' if n == 1 else ''} {m[2]} ({m[3]})."
    p = re.sub(r'The printed credit lines of (\d+) \[\[Players Committee\]\] ' + VC + r' name ([^"\n(]+?) \(([^)\n]+)\)\.', lines, p)
    # pointers and method talk
    p = cut(p, r'The same credits are listed under ' + CC + r' on (?:\[\[Card Credits\]\]|the Card Credits page)\.', log, 'same credits listed under L on L: cut (link kept in See also)')
    p = cut(p, r'The full list of (?:everyone|people) credited (?:on Virtual cards )?is at ' + CC + r'\.', log, 'full list of everyone credited: cut (link kept in See also)')
    p = cut(p, re.escape(title) + r' is listed on ' + CC + r'\.', log, 'X is listed on Card Credits: cut (link kept in See also)')
    p = cut(p, r"The tables? gives? each card, (?:its side, )?its set and the set's release date(?:, the card it was made from \(the title in the strip along the card's bottom edge, when it differs\))?(?:, and the credit exactly as printed)?\.", log, 'The tables give each card: cut')
    p = cut(p, r"They also give the card it was made from \(the title in the strip along the card's bottom edge, when it differs\) and the credit exactly as printed\.", log, 'The tables give each card: cut')
    p = cut(p, r"''Year'' is the set's release date \(Virtual Sets\) or the date its official text took effect \(Virtual Blocks\), as given in the set's article\.", log, 'Year is the set release date: cut')
    p = cut(p, r'Alternate-image \(AI, ALT\) and back faces are counted as separate cards, as on \[\[Card Credits\]\]\.', log, 'AI/ALT counted separately: cut')
    p = cut(p, r"The (?:occasions|events) named in the concept credits date from \d{4}(?: to \d{4})?\.", log, 'occasions date from: cut (in table)')
    # facts that the quoted credit lines in the table already print
    for m in list(re.finditer(r'The cards? prints? the credit as ("[^"\n]*"(?:(?:,| and|, and) "[^"\n]*")*)\.', p)):
        if rows and all(q in plain or q in quotes for q in re.findall(r'"([^"]*)"', m[1])):
            p = cut(p, re.escape(m[0]), log, 'card prints the credit as Q: cut (in table)')
    for m in list(re.finditer(r"The credit points to (\w+)[^\n]*?\.(?= [A-Z]|<|\s*$)", p)):
        if m[1].lower() in quotes.lower():
            p = cut(p, re.escape(m[0]), log, 'credit points to site: cut (in table)')
    for m in list(re.finditer(r'The same credit line also names ([^\[\]\n]+?)\.(?= |\n|$|<)', p)):
        if all(x.strip() in plain for x in re.split(r', and |, | and ', m[1])) or m[1] in plain:
            p = cut(p, re.escape(m[0]), log, 'same credit line also names: cut (in table)')
    # occasion sentences repeat the linked credit lines
    for m in list(re.finditer(r'The (?:printed )?concept credits? (?:names? where the concept was won|names? the tournaments? or awards? with the concept|also names? the events? or awards? the concept came from): [^\n]*?(?=\.(?: The | [A-Z][\w’\' .-]+ is |<ref|\s*\n|\s*$))\.', p)):
        cells = ' '.join(str(v) for r in rows for v in r.values())
        what = re.sub(r' ?\(\d+ cards?\)', '', m[0].split(': ', 1)[1].rstrip('.'))
        if '[[' not in what and '"' not in what and all(x in plain for x in re.split(r' and |; |, ', what)):
            p = cut(p, re.escape(m[0]), log, 'occasion of the concept credit: cut (linked in table)')
            continue
        lk = [x for x in re.findall(r'\[\[([^\]|]+)', m[0])]
        txt = [x for x in re.findall(r'(?:\|)([^\]]+)\]\]', m[0]) if not x.startswith(('•', 'Virtual'))]
        if lk and all('[[' + x in cells for x in lk) and all(x in plain for x in txt) and all(x in plain for x in re.findall(r'"([^"\[]+)"', m[0])):
            p = cut(p, re.escape(m[0]), log, 'occasion of the concept credit: cut (linked in table)')
    p = cut(p, r'Concept credits often name the tournament or award at which the concept was won\.', log, 'Concept credits often name: cut')
    p, k = re.subn(r'\[?\[?Card Credits(?:\]\])? lists a similarly printed name separately, without merging the two: (' + CC + r')\.', r'[[Card Credits]] also lists \1.', p)
    # sets
    p = re.sub(r'The credited (cards?) (?:is|are|was printed|were printed) in ', lambda m: f"The {m[1]} {'is' if m[1] == 'card' else 'are'} in ", p)
    p = re.sub(r', sets? dated (\d{4}(?:–\d{4})?) on this wiki(?=\.)', r' (\1)', p)
    p = re.sub(r', dated (\d{4}(?:–\d{4})?) on this wiki(?=\.)', r' (\1)', p)
    p = re.sub(r', so the credited cards span [\d–]+(?=\.)', '', p)
    p = re.sub(r'The credited (cards?) (is|are) ', r'The \1 \2 ', p)
    if any('†' in v for r in rows for v in r.values()):
        p = re.sub(r', sets released (?:in \d{4}|from \d{4} to \d{4})(?=\.)', '', p)   # wrong for the dated-later blocks; the table has the dates
    # one card: name it in the sentence that gives the credit
    if len(rows) == 1:
        r = rows[0]
        card, st = r['Card'], r['Set']
        m = re.search(r'((?:is credited with the (?:image on|original concept of)|whose image is used on) one \[\[Players Committee\]\] \[\[Virtual cards\|Virtual card\]\])(: \[\[[^\]]+\]\])?\.' + TR, p, re.S)
        s = re.search(r' ?The card is (?:(\[\[[^\]]+\]\])(?: \(back\))?, )?in (?:the )?' + re.escape(st) + r'(?:,? \(?(?:released |cards first released )?([^().\n]+?)\)?)?\.(?!<ref)', p)
        if m and s and re.fullmatch(r'\[\[[^\]]+\]\](?: \(back\))?', card):
            y = (s[2] or r['y'] or '').strip()
            yy = re.search(r'\d{4}(?:–\d{4})?$', y)
            y = (', ' + yy[0]) if yy else ''
            full = r['y'] and s[2] and (s[2] in r['y'] or re.search(r'\d{4}', r['y']))
            p = p.replace(s[0], '', 1)
            p = p.replace(m[0], f"{m[1]}, {card} ({st}{y}).{m[3]}", 1)
            log['one-card credit: card and set named in one sentence'] += 1
    if p != n0:
        log['card credit prose reworded'] += 1
    return p


def credit_rule(title, t, log):
    if '== Card credits ==' not in t or 'Virtual card' not in t:
        return t
    t0 = t
    secs = split_secs(t)
    ci = sec_index(secs, 'Card credits')
    s = secs[ci]
    rows = table_rows(s)
    if not rows:
        return t
    anchors = re.findall(CC, t)
    # the wiki citing itself
    t2 = re.sub(r'<ref name="cardcredits">\[\[Card Credits\]\], SWCCG Wiki[^<]*</ref>|<ref name="cardcredits" ?/>', '', t)
    if t2 != t and 'name="cardcredits"' not in t2:
        t = t2
        log['citation of the wiki itself (Card Credits): cut'] += 1
        secs = split_secs(t)
        s = secs[ci]
    quotes = ' '.join(r['credit'] for r in rows)
    lead_has = re.search(r'credited (?:on|for|with)[^.\n]*Virtual card|whose image is used on', secs[0])
    # drop section sentences that repeat the lead
    if lead_has:
        def rep(m):
            log['printed credit lines of N cards: cut (in lead)'] += 1
            return ''
        s2 = re.sub(r'The printed credit lines of \d+ \[\[Players Committee\]\] \[\[Virtual cards\|Virtual card\]\]s? name ' + re.escape(title) + r' \(\d+ (?:image|original concept) credits?\)\.(<ref name="([^"]+)" />)? ?', lambda m: rep(m) if not m[1] or 'name="%s"' % m[2] in secs[0] else m[0], s)
        s = s2
    s2 = re.sub(r'(?:One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|\d+) cards? in all \([^)\n]*\)\.(<ref name="([^"]+)" />)? ?', lambda m: '' if (not m[1] or 'name="%s"' % m[2] in secs[0] + s.replace(m[0], '')) and re.search(r'=== [^=\n]*\([^)\n]*cards?\) ===', s) else m[0], s)
    if s2 != s:
        log['N cards in all: cut (in heading)'] += 1
        s = s2
    # list of occasions: every line repeats a credit line in the table
    m = re.search(r"\n(?:Concept credits often name the tournament or award at which the concept was won\.(?:" + REFS + r')*)? ?Those printed for [^\n:]*:\n((?:\* [^\n]*\n?)+)', s, re.S)
    if m:
        lk = [x for x in re.findall(r'\[\[([^\]|]+)', m[1])]
        rest = s.replace(m[0], '\n')
        qs = [re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', q) for q in re.findall(r'^\* "([^"]*)"', m[1], re.M)]
        plain = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', quotes)
        if all('[[' + x in rest or '[[' + x in t.replace(m[0], '') for x in lk) and all(q in plain for q in qs):
            s = rest
            log['Those printed for X: list cut (in table)'] += 1
    s = re.sub(r"<small>† Virtual Blocks 1–5 date from the Players Committee's reorganization of its earlier virtual cards; the date shown is the Virtual Block's official text date on its set page\. The card's concept can be older, as the occasion in its credit shows\.</small>", "<small>† Date of the Virtual Block's official text. Virtual Blocks 1–5 reorganized earlier virtual cards, so a card can be older.</small>", s)
    s = re.sub(r'\n?<!-- Also add to == See also ==: [^\n]*?-->\n?', '\n', s)
    # prose paragraphs of the section
    lines = s.split('\n')
    for i, l in enumerate(lines):
        if l and l[0] not in '={|!*<[':
            lines[i] = cred_para(title, l, rows, log).strip()
        elif l.startswith('[[') and not l.startswith(('[[File', '[[Category')):
            lines[i] = cred_para(title, l, rows, log).strip()
        elif l.startswith("''Year''"):
            lines[i] = cred_para(title, l, rows, log).strip()
    s = '\n'.join(lines)
    s = re.sub(r'\n{3,}', '\n\n', s)
    secs[ci] = s
    if lead_has:
        L = secs[0].split('\n')
        for i, l in enumerate(L):
            if re.search(r'credited (?:on|for|with)[^.\n]*Virtual card|whose image is used on', l) and not l.startswith('[[File'):
                L[i] = cred_para(title, l, rows, log)
        secs[0] = '\n'.join(L)
    # a "Concept credits" section that only repeats the table
    k = sec_index(secs, 'Concept credits')
    if k is not None:
        body = secs[k]
        bl = [l for l in body.split('\n')[1:] if l.startswith('*')]
        if bl and all(re.fullmatch(r'\* The concept credit on \[\[[^\]]+\]\](?: \(back\))? names \[\[[^\]]+\]\]\.', l) for l in bl):
            others = ''.join(x for j, x in enumerate(secs) if j != k)
            if all('[[' + x in others for l in bl for x in re.findall(r'\[\[([^\]|]+)', l)) and all(re.search(r'names \[\[(?:[^\]|]*\|)?([^\]]+)\]\]', l)[1] in re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', quotes) for l in bl):
                tail = '\n'.join(l for l in body.split('\n')[1:] if not l.startswith('*')).strip('\n')
                secs[k] = tail + '\n' if tail else ''
                if k and not secs[k - 1].endswith('\n\n'):
                    secs[k - 1] = secs[k - 1].rstrip('\n') + '\n\n'
                log['Concept credits section: cut (same lines in table)'] += 1
    t = ''.join(secs)
    if t != t0:
        if anchors:
            own = [a for a in anchors if a not in t]
            if own:
                a = re.match(r'\[\[(Card Credits#[^\]|]+)', own[0])[1]
                t = see_also_link(t, 'Card Credits', f'[[{a}|Card Credits]]')
    return t


def transform(title, text, log=None):
    from collections import Counter
    log = Counter() if log is None else log
    if re.fullmatch(r'People/[^/]+', title):
        t = text.replace(' The table is sortable by any column.', '')
        return re.sub(r'(\|\| )Finished #(\d+) (at|in) ', lambda m: f'{m[1]}Finished {ordinal(m[2])} {m[3]} ', t)
    if protected(title, text) or not re.search(r'\[\[Category:(?:People|Players|Squadron Members|Retro League)[\]|]', text):
        return text
    t = text
    secs = split_secs(t)
    new = lead_rules(title, secs[0], t, log)
    if new != secs[0]:
        t = new + ''.join(secs[1:])
    t = lists_rule(title, t, log)
    t = retro_rule(title, t, log)
    t = squadron_rule(title, t, log)
    t = credit_rule(title, t, log)
    n = re.sub(r'\|Named at the (\[\[[^\]]+\]\]); which face unmarked\.?(?=\n)', r'|Named in this \1 photograph.', t)
    if n != t:
        t = n
        log['caption "which face unmarked": plain'] += 1
    # a second "Tournament Results" heading over a plain list of links is the See also section
    if '== See also ==' not in t:
        n = re.sub(r'\n== Tournament Results ==(\n+(?:\* \[\[[^\]\n]+\]\]\n?)+\s*(?:$|\{\{#if|\[\[Category|==))', r'\n== See also ==\1', t)
        if n != t and '== Tournament Results ==' in n:
            t = n
            log['second Tournament Results heading: See also'] += 1
    if t != text:
        t = re.sub(r'\n== Sources ==\s*(?=\n== |\n\{\{#if:1)', '\n', t)
        t = ''.join(x if x.startswith('<blockquote') else re.sub(r'\n{3,}(?=\S)', '\n\n', x) for x in re.split(r'(<blockquote.*?</blockquote>)', t, flags=re.S))
        if t.count(REFHEAD) == 1 and '== References ==' not in t:
            t = t.replace(REFHEAD, '== References ==\n<references />')
            log['#if References heading: plain heading'] += 1
    return t
