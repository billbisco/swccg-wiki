'''Infobox data for Template:Card: Capacity, Permanent pilot and Permanent astromech rows on starship and vehicle pages.
  python3 capacity.py <outdir>   (env CH_DATA = data folder; CH_TOOLS = folder with common.py, default ../characteristics)
writes <outdir>/data.json, <outdir>/diff.json, bucket_<X>.wiki (one per first letter), row.wiki and dispatch.wiki.
Every version page is decided from its own game text. A page without game text takes the rows from the pages of its own
set, else from the first page of its family that has text; a Japanese page follows the family's first printing; an English
reprint page (language=en) is read from its own text. Text this parser cannot read is reported and stops the run:
nothing is guessed. Judgments for single pages belong in OVERRIDE, with the reason.'''
import sys, os, re, json, collections
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.environ.get('CH_TOOLS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'characteristics'))]
from common import DATA, FAM, clean, famkey
TYPES = ('Starship', 'Vehicle')
ALL = [json.loads(l) for l in open(os.path.join(DATA, 'wiki_cards.jsonl'), encoding='utf-8')]
CARDS = [c for c in ALL if c.get('type') in TYPES]
OVERRIDE = {}        # page: (dict(cap=[...], pp=..., pps=bool, pa=...), reason)
NUM = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'a': 1, 'an': 1}
KINDS = ['pilot', 'driver', 'pilot or passenger', 'rider', 'passenger', 'astromech', 'vehicle', 'speeder bike', 'STAP',
         'starfighter', 'droid starfighter', 'TIE', 'corvette']
KRX = r"pilots? or passengers?|pilots?|drivers?|'riders?' \(passengers?\)|passengers?|astromechs?|vehicles?|speeder bikes?|STAPs?|droid starfighters?|starfighters?|TIEs?|corvettes?"
class Unread(Exception): pass
def plain(t):
    t = clean((t or '').replace('{{!}}', '|'))
    # clean() turns [[Page{{!}}label]] into Page|label: keep the label
    t = re.sub(r"[\w•'’\-# ]*?(?:\([^()|]*\))?\|", '', t) if '|' in t else t
    t = t.replace('‘', "'").replace('’', "'").replace('“', '"').replace('”', '"').replace('\xa0', ' ')
    return re.sub(r'\s+', ' ', t).strip()
def text(raw):
    '''Printed words of a game text field: links show their label, notes and markup are gone'''
    t = re.sub(r"\[\[(?:[^\[\]]*?(?:\{\{!\}\}|\|))?([^\[\]|{}]*)\]\]", r'\1', raw or '')
    return plain(t)
def key(k):
    k = k.lower() if not re.match(r'TIE|STAP', k) else k
    if k.startswith("'rider"): return 'rider'
    if ' or ' in k: return 'pilot or passenger'
    return k.rstrip('s')
def item(s, carry, src):
    '''One thing a "May add" sentence lists -> (kind, line)'''
    s = s.strip(); cond = []
    def paren(m):
        x = m.group(1).strip().rstrip('.')
        if re.match(r'passengers?$', x): return m.group(0)                  # 'rider' (passenger)
        if x == '•': return ''
        if re.match(r'(once per game, )?may ▼', x): return ''               # a deploy action, not a limit
        x = re.sub(r'^must be (an? )?', '', x)
        if x == 'or bounty hunter': cond.append('+' + x); return ''
        x = re.sub(r'^one must be (an? )?', 'one ', x)
        x = re.sub(r'\bor an? ', 'or ', x)
        cond.append(x); return ''
    s = re.sub(r'\s*\(([^()]*)\)', lambda m: (' ' + r if (r := paren(m)) else ''), s).strip()
    s = re.sub(r'\s+', ' ', s)
    def out(n, k, who=None):
        plur = n == 'unlimited' or n > 1
        w = 'pilots or passengers' if k == 'pilot or passenger' and plur else k + ('s' if plur and k != 'pilot or passenger' else '')
        c = [who] if who else []
        for x in cond:
            if x.startswith('+'): c[-1] += ', ' + x[1:]
            elif x.startswith('or ') and c: c[-1] = re.sub(' only$', '', c[-1]) + ' ' + x
            else: c.append(x)
        return k, f"{'Unlimited' if n == 'unlimited' else n} {w}" + (f" ({'; '.join(c)})" if c else '')
    m = re.fullmatch(r"(?:(\d+|one|two|three|four|five|six|unlimited) )?(?:(unique alien|alien|Jedi|clone|Republic|\[First Order\]|\[Trade Federation\]) )?(" + KRX + ')', s, re.I)
    if m:
        n = m.group(1).lower() if m.group(1) else carry
        if n is None: raise Unread(src)
        n = n if n == 'unlimited' else int(NUM.get(n, n))
        q = m.group(2); return out(n, key(m.group(3)), q.strip('[]') if q else None)
    m = re.fullmatch(r"(?:(1|an?) )?(.+?) as (?:an? )?('rider' \(passenger\)|pilot|driver|passenger)", s)
    if m:
        who = m.group(2)
        generic = m.group(1) is not None or 'spy' in ' '.join(cond)
        return out(1, key(m.group(3)), who if generic else who + ' only')
    if re.fullmatch(r'\[A New Hope\] R2-D2', s): return out(1, 'astromech', 'R2-D2 only')
    if s == 'Phantom': return out(1, 'starfighter', 'Phantom only')
    raise Unread(src)
IGNORE = re.compile(r"^(may add )(?:one destiny|\d+ to |ability of |power destin|\[Light Side\])", re.I)
def capacity(t):
    got = []
    m = re.search(r'Requires 1 pilot to use', t)                         # Two-Player / Premiere T-16s
    if m: got.append(('pilot', '1 pilot'))
    for m in re.finditer(r"(?<!not )(?<!Opponent )\bMay (?:add|carry) ((?:\([^()]*\)|[^.()])*)", t):
        if IGNORE.match(m.group(0)) or m.group(0).startswith('may'): continue
        body = m.group(1).strip()
        if re.search(r', or \d', body):                                  # TIE Scout: a choice, printed as one
            got.append(('pilot', body)); continue
        carry = None
        parts = re.split(r', and |, | and (?![^()]*\))', re.sub(r'\([^()]*\)', lambda x: x.group(0).replace(',', '\x01').replace(' and ', '\x02'), body))
        for p in parts:
            p = p.replace('\x01', ',').replace('\x02', ' and ')
            x = re.match(r'(unlimited)\b', p, re.I)
            if x: carry = 'unlimited'
            got.append(item(p, carry, m.group(0)))
    seen = sorted(got, key=lambda x: KINDS.index(x[0]))
    seen = [x for i, x in enumerate(seen) if x not in seen[:i]]          # two-faced card: both faces print the same capacity
    ks = [k for k, _ in seen]
    if len(set(ks)) != len(ks): raise Unread('same kind twice: ' + repr(seen))
    return [l for _, l in seen]
def permanent(t):
    '''(text of the Permanent pilot row, plural?, "driver" or "pilot")'''
    ms = [m for m in re.finditer(r'\bPermanent ([Pp]ilot|[Dd]river)(s?)(?: aboard)? (?:(is|are) |(provides?) )((?:\([^()]*\)|[^.()])*)', t)]
    if not ms:
        if re.search(r'Has a permanent driver', t): return 'yes', False, 'driver'
        if re.search(r'\bPermanent ([Pp]ilot|[Dd]river)s? aboard\b', t): raise Unread('permanent pilot: ' + t)
        return None
    if len(ms) > 1: raise Unread('permanent pilot twice: ' + t)
    kind, pl, isare, prov, b = ms[0].groups(); pl = bool(pl); kind = kind.lower()
    if prov:
        m = re.match(r'(no ability|(?:total )?ability of (\d+)|(\d+) ability)\b', b)
        if not m: raise Unread(t)
        if m.group(1) == 'no ability': return 'no ability', pl, kind
        n = m.group(2) or m.group(3); return ('total ability ' if pl else 'ability ') + n, pl, kind
    if not b.startswith('•'): raise Unread(t)
    if not pl:
        m = re.match(r"•([^,.]+?),? who (?:provides ability of (\d+))?", b + ' ')
        if not m: raise Unread(t)
        return m.group(1) + (f' (ability {m.group(2)})' if m.group(2) else ''), False, kind
    head = re.split(r', who |: provide', b)[0]
    names = re.findall(r'•([^,•]+?)(?=,| and |$)', head)
    m = re.search(r'provide (?:total )?ability of (\d+)', b)
    if m: return ', '.join(names) + f' (total ability {m.group(1)})', True, kind
    m = re.match(r'•(\S+), who provides ability of (\d+), and •([\w\-]+)$', b)
    if m: return f'{m.group(1)} (ability {m.group(2)}), {m.group(3)}', True, kind
    raise Unread(t)
def read(t):
    '''Rows for one game text'''
    t = re.sub(r"\.(['\")])", r'\1.', t)                                   # "(may ▼ here.) During" -> sentence ends after the bracket
    d = {}
    c = capacity(t)
    if c: d['cap'] = c
    p = permanent(t)
    if p: d['pp'], d['pps'], d['ppk'] = p
    m = re.search(r'Permanent astromech(?: aboard)? is •([\w\-]+)', t)
    if m: d['pa'] = m.group(1)
    elif re.search('Permanent astromech', t): raise Unread(t)
    return d
NAMED = {'Han': 3, 'Chewie': 2, 'Darth Vader': 6, 'DS-61-2': 2, 'DS-61-3': 2}     # Advanced Rulebook 2023, Appendix A entries of these cards
def each(c, d):
    '''Permanent pilots that share a printed total: how many there are and the ability of each. Players Committee Advanced Rulebook 2023,
    "Starships - permanent pilot": one non-unique permanent pilot has the total divided by the number of pilots, rounded up; named pilots
    have the ability of their Appendix A entry.'''
    m = re.match(r'(?:(.+) \()?total ability (\d+)\)?$', d.get('pp') or '')
    if not m: return d
    tot = int(m.group(2))
    if m.group(1):
        ns = m.group(1).split(', ')
        if sum(NAMED[n] for n in ns) != tot: raise Unread(c['page'] + ': named pilots do not add up to ' + str(tot))
        return dict(d, pp=', '.join(f'{n} (ability {NAMED[n]})' for n in ns))
    n = sum(int(x or 1) for x in re.findall(r'\[\[(?:Permanent )?Pilot\]\](?: ×(\d+))?', c.get('icons') or ''))
    if n < 2: raise Unread(c['page'] + ': several permanent pilots but %d Pilot icons' % n)
    return dict(d, pp=f'{n} pilots, ability {-(-tot // n)} each (total {tot})')
def build():
    data, why, notext, unread = {}, {}, [], []
    own = {}
    def rd(c, f='game_text'):
        try: return each(c, read(text(c.get(f))))
        except Unread as e: unread.append((c['page'], str(e))); return {}
    for c in CARDS:
        if c.get('language') == 'ja': continue
        f = 'game_text' if c.get('game_text') else 'printed_game_text'
        if c.get(f): own[c['page']] = rd(c, f); why[c['page']] = 'own text'
    for c in CARDS:
        p = c['page']
        if p in OVERRIDE: data[p], why[p] = OVERRIDE[p]; continue
        if p in own: data[p] = own[p]; continue
        fam = [m for m in FAM.get(famkey(c), []) if m['page'] in own]
        if c.get('language') == 'ja': src = fam[:1]
        else: src = [m for m in fam if m.get('set') == c.get('set')][:1] or fam[:1]
        if not src: notext.append(p); continue
        data[p] = own[src[0]['page']]; why[p] = ('Japanese, as ' if c.get('language') == 'ja' else 'no text, as ') + src[0]['page']
    return data, why, notext, unread
def row(d):
    a = [f'c{i}={x}' for i, x in enumerate(d.get('cap', []), 1)]
    if d.get('pp'): a.append('p=' + d['pp'] + ('|pl=1' if d.get('pps') else '') + ('|driver=1' if d.get('ppk') == 'driver' else ''))
    if d.get('pa'): a.append('a=' + d['pa'])
    return '{{Card capacity row|' + '|'.join(a) + '}}' if a else None
LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
def bucket(p): return p[0].upper() if p[0].upper() in LETTERS else ('0' if p[0].isdigit() else None)
HEAD = "<includeonly>{{#switch:{{{page|}}}\n"
def btext(b, d):
    g = collections.OrderedDict()
    for p in sorted(d): g.setdefault(d[p], []).append(p)
    o = [('|' + '\n|'.join(x.replace('=', '{{=}}') for x in ps) + '=' + r) for r, ps in sorted(g.items(), key=lambda x: x[1][0])]
    return (HEAD + '\n'.join(o) + "\n|#default=\n}}</includeonly><noinclude>\nCapacity and permanent pilots of the starship and vehicle pages whose title starts with " + ('a digit' if b == '0' else b) +
            ", for [[Template:Card capacity/data]]. Generated from card data by swccg-wiki <code>authoring/capacity/capacity.py</code>; regenerate rather than edit by hand. "
            "When a card page is created or moved, add its title here.\n\n[[Category:Templates]]\n</noinclude>")
NC = 5
def rowtpl():
    o = '<includeonly>{{#switch:{{{c1|}}}|none|=|#default=<tr><th>[[Capacity]]</th><td>{{{c1}}}'
    o += ''.join('{{#if:{{{c%d|}}}|<br />{{{c%d}}}}}' % (i, i) for i in range(2, NC + 1)) + '</td></tr>}}'
    o += ('{{#switch:{{{p|}}}|none|=|#default=<tr><th>[[Permanent Pilot|Permanent {{#if:{{{driver|}}}|driver|pilot}}{{#if:{{{pl|}}}|s}}]]</th><td>{{{p}}}</td></tr>}}'
          '{{#if:{{{a|}}}|<tr><th>[[Capacity|Permanent astromech]]</th><td>{{{a}}}</td></tr>}}</includeonly><noinclude>\n')
    return o + '''Infobox rows for [[Template:Card]] on [[starship]] and [[vehicle]] pages: \'\'\'Capacity\'\'\' (what the card can carry), \'\'\'Permanent pilot\'\'\' and \'\'\'Permanent astromech\'\'\'. A row with no value is left out.

Parameters:
* <code>c1</code> to <code>c5</code>: one short line per kind, with any limit in brackets: <code>2 pilots</code>, <code>1 pilot (alien)</code>, <code>4 TIEs</code>. <code>none</code> in <code>c1</code> leaves the row out.
* <code>p</code>: the permanent pilot, as <code>ability 2</code>, <code>2 pilots, ability 2 each (total 4)</code> or <code>Boba Fett (ability 3)</code>; <code>none</code> leaves the row out. <code>pl=1</code> makes the label plural and <code>driver=1</code> makes it \'\'Permanent driver\'\'.
* <code>a</code>: the name of a permanent astromech.

Template:Card calls it from the article's <code>|capacity=</code> / <code>|permanent_pilot=</code> / <code>|permanent_astromech=</code> fields or, when the article sets none of them, from [[Template:Card capacity/data]].

Example: <code><nowiki>{{Card capacity row|c1=6 pilots|c2=8 passengers|c3=2 vehicles|c4=4 TIEs|p=ability 1}}</nowiki></code>

[[Category:Templates]]
</noinclude>'''
def dispatch(bs):
    let = [b for b in bs if b != '0']
    call = lambda x: '{{Card capacity/data/' + x + '|page={{{page|}}}}}'
    o = '<includeonly>{{#switch:{{padleft:|1|{{{page|}}}}}|' + '|'.join(let) + '=' + call('{{padleft:|1|{{{page|}}}}}')
    if '0' in bs: o += '|0|1|2|3|4|5|6|7|8|9=' + call('0')
    o += '|#default=}}</includeonly><noinclude>\n'
    return (o + 'Picks the capacity data bucket for a starship or vehicle page by the first letter of its title, so [[Template:Card]] shows the [[Capacity]] and [[Permanent Pilot]] infobox rows on every version page without a per-page field. Buckets: '
            + ' · '.join('[[Template:Card capacity/data/%s|%s]]' % (b, b) for b in bs) + '. A letter with no bucket shows nothing; add the letter here when you create a new bucket. Each bucket maps card page titles to [[Template:Card capacity row]].\n\n'
            'Generated from card data by swccg-wiki <code>authoring/capacity/capacity.py</code>: each version page is read from its own game text. Check with <code>capacity_lint.py</code>.\n\n[[Category:Templates]]\n</noinclude>')
def buckets(data):
    B, odd = collections.defaultdict(dict), []
    for p, d in data.items():
        r = row(d)
        if not r: continue
        b = bucket(p)
        if b: B[b][p] = r
        else: odd.append(p)
    return B, odd
def tally(data):
    k = collections.Counter()
    for d in data.values():
        for l in d.get('cap', []):
            k[re.sub(r'^(\d+|Unlimited) | \(.*', '', l).rstrip('s').replace('pilots or', 'pilot or') if ', or ' not in l else 'choice'] += 1
        if d.get('pp'): k['permanent ' + d['ppk'] + ' row'] += 1
        if d.get('pa'): k['permanent astromech row'] += 1
        k['pages with a row' if d else 'pages with no row'] += 1
        if d.get('cap'): k['pages with Capacity'] += 1
    return k
if __name__ == '__main__':
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    data, why, notext, unread = build()
    B, odd = buckets(data)
    json.dump(data, open(od + '/data.json', 'w'), indent=0, ensure_ascii=False, sort_keys=True)
    json.dump(dict(why={p: w for p, w in why.items() if w != 'own text'}, no_text=notext, unread=unread, odd=odd,
                   no_row=sorted(p for p, d in data.items() if not d)), open(od + '/diff.json', 'w'), indent=0, ensure_ascii=False)
    w = lambda n, t: open(os.path.join(od, n), 'w', encoding='utf-8').write(t)
    for b, d in B.items(): w('bucket_' + b + '.wiki', btext(b, d))
    w('row.wiki', rowtpl()); w('dispatch.wiki', dispatch(sorted(B)))
    print('pages', len(CARDS), dict(tally(data)), 'max lines', max(len(d.get('cap', [])) for d in data.values()))
    print('buckets', len(B), 'odd titles', odd, 'no text anywhere', notext, 'unread', len(unread))
    for u in unread: print('UNREAD', *u, sep=' | ')
    sys.exit(1 if unread or odd else 0)
