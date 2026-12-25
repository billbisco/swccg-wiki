'''Starship, vehicle and creature groups: what a card counts as when another card names a group.
Reads the same card data as gen.py (CH_DATA). Membership is decided page by page from that version's own title, class line,
icons, lore and game text; a page that lacks the field takes it from the pages of its own set, then from its family.
Rule sources: Players Committee Advanced Rulebook (2023), Chapter 9 (Starships, Vehicles, Creatures) and Appendix D
(Identifying Cards, Defined Attributes, Specific Rulings); Decipher Glossary 2.0 and Glossary Supplement.'''
import os, sys, re, json, collections
os.environ.setdefault('CH_DATA', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'characteristics', 'data'))
sys.path.insert(0, os.environ.get('CH_TOOLS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'characteristics')))
from common import *
from gen import sentences
ALL = [json.loads(l) for l in open(os.path.join(DATA, 'wiki_cards.jsonl'), encoding='utf-8')]
TY = ('Starship', 'Vehicle', 'Creature')
SV = [c for c in C if c.get('type') in TY]
LANG = collections.defaultdict(list)
for c in ALL:
    if c.get('language') and c.get('type') in TY: LANG[famkey(c)].append(c)
SF = {k: [c for c in l if c.get('type') in TY] for k, l in FAM.items()}
SF = {k: l for k, l in SF.items() if l}
ICON = collections.OrderedDict([
    ('Independent', r'Independent Starship|Independent'), ('Republic', r'Republic'), ('Trade Federation', r'Trade Federation'),
    ('Separatist', r'Separatist'), ('Clone Army', r'Clone Army'), ('Resistance', r'Resistance'), ('First Order', r'First Order')])
# the slip image shows the blue wheel (Independent) and the droid head (Nav Computer); the wiki field reads "Nav Computer, Astromech"
ICONFIX = {'Stinger (V) (Virtual Set 12: Martyrs & Magistrates) (Original)': ['Independent', 'Nav Computer', 'Scomp Link'],
           'Stinger (V) (Virtual Set 12: Martyrs & Magistrates) (PC Errata 2008 slip)': ['Independent', 'Nav Computer', 'Scomp Link']}
def icons(c):
    if c['page'] in ICONFIX: return ICONFIX[c['page']]
    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", '', c.get('icons') or '', flags=re.S)
    o = [a.split('|')[0].replace(' (icon)', '').strip() for a in re.findall(r'\[\[([^\]]*)\]\]', s)]
    plain = re.sub(r'\[\[[^\]]*\]\]', ' ', s)          # some slips name the icon without a link
    return o + [n for n in ICON if re.search(r'\b' + n + r'\b', plain)]
def cls(c):
    m = clean(c.get('model'))
    if not m and ':' in (c.get('subtype') or ''): m = clean(c['subtype'].split(':', 1)[1])
    m = re.sub(r'\bTie\b', 'TIE', re.sub(r'\b([ABXY])[ -][Ww]ing\b', r'\1-wing', m))
    m = re.sub(r'\bTIE[/ ]([A-Za-z]{2})(s?)\b', lambda x: 'TIE/' + x.group(1).lower() + x.group(2).lower(), re.sub(r'\bTIE/LNS\b', 'TIE/lns', m))
    return m.replace('Advanced X1', 'Advanced x1').replace('SPEEDER BIKE', 'Speeder Bike').replace('-Class', '-class').replace('Jm 5000', 'JM 5000')
def sub(c): return clean((c.get('subtype') or '').split(':')[0])
def text(c, f):
    t = clean(c.get(f) or (c.get('printed_' + f) if c.get('language') else '') or '')
    return '' if re.match(r'\W*not preserved', t, re.I) else t
SQ = ['Red', 'Gold', 'Green', 'Blue', 'Gray', 'Rogue', 'Phoenix', 'Bravo', 'Black', 'Obsidian', 'Onyx', 'Saber', 'Scythe', 'Scimitar', 'Alpha', 'DFS', 'Death']
def sq_ev(n):
    def f(c):
        o = []
        t = norm(c.get('title'))
        if n != 'Death' and re.search(r'\b' + n + r"(?: Squadron)?[ -]\d+\b", t) or re.search(r'\b' + n + r' Squadron\b', t): o.append(('title', t))
        if n == 'Bravo' and re.match(r'Bravo Fighter\b', t): o.append(('title', t))
        if n == 'Rogue' and re.match(r'Rogue One\b', t): o.append(('ruling', 'the Advanced Rulebook entry for Admiral Raddus treats Rogue One as a Rogue Squadron starship'))
        for s in sentences(text(c, 'lore')):
            if re.search(r'\b' + n + r' Squadron\b', s): o.append(('lore', s))
        g = text(c, 'game_text')
        if n == 'Black' and re.search(r'add 9 to total power of', g): o.append(('game text', 'Permanent pilots aboard … add 9 to total power of •Vader’s Custom TIE, •Black 2 and •Black 3'))
        if n == 'Black' and re.match(r"Vader['’]s Custom TIE\b", t): o.append(('ruling', 'named as a Black Squadron starship in the Advanced Rulebook'))
        return o
    return f
def icon_ev(n):
    rx = re.compile(r'^(?:' + ICON[n] + r')$')
    return lambda c: [('icon', n)] if any(rx.match(i) for i in icons(c)) else []
def noicon(side):
    return lambda c: [('no icon', '')] if c.get('side') == side and not any(re.match(r'^(?:' + r + r')$', i) for i in icons(c) for r in ICON.values()) else []
def word_ev(rx, titles=True, not_title=None):
    r = re.compile(rx, re.I)
    def f(c):
        o = []
        if r.search(cls(c)): o.append(('class', cls(c)))
        t = norm(c.get('title'))
        if titles and r.search(t) and not (not_title and re.search(not_title, t)): o.append(('title', t))
        return o
    return f
def dock_ev(c):
    m = re.search(r'\[?ship[- ]docking\]?(?: capability)?', text(c, 'game_text'), re.I)
    o = [('game text', 'Has ship-docking capability.')] if m else []
    if sub(c) == 'Capital': o.append(('capital', ''))
    return o
def lore_ev(rx):
    r = re.compile(rx, re.I)
    return lambda c: [('lore', s) for s in sentences(text(c, 'lore')) if r.search(s)]
def ruled(d, base):
    '''members by a named ruling (exact title) as well as by the base test'''
    def f(c):
        t = re.sub(r' \(V\)$', '', norm(c.get('title')))
        o = base(c) if base else []
        if t in d: o = o + [('ruling', d[t])]
        return o
    return f
def parasite_ev(c):
    m = re.search(r'\bParasite:(?!\s*None)[^.]*\.', text(c, 'game_text'))
    if m: return [('game text', m.group(0).strip())]
    t = re.sub(r' \(.*', '', norm(c.get('title')))
    return [('ruling', 'named as a parasite in the Advanced Rulebook; this printing says how it attaches in other words')] if t in ('Mynock', 'Vine Snake', 'Bog-wing') else []
def selective_ev(c):
    if norm(c.get('title')) == 'One-Arm': return [('game text', 'For remainder of game, all wampas are selective creatures.')]
    return [('icon', 'Selective Creature')] if any(re.match(r'Selective', i) for i in icons(c)) else []
AR = 'Advanced Rulebook ruling'
MT = {'Bright Hope': AR, 'Luminous': AR}
class G:
    def __init__(s, key, types, fn, field, page, label=None, show=None, section=None): s.__dict__.update(key=key, types=types, fn=fn, field=field, page=page, label=label or key, show=show, section=section)
GR = collections.OrderedDict()
def add(*a, **k): g = G(*a, **k); GR[g.key] = g
S, V, K = ('Starship',), ('Vehicle',), ('Creature',)
Y = lambda c: True
noclass = lambda rx: (lambda c: not re.search(rx, cls(c), re.I))
add('Rebel starship', S, noicon('Light'), 'icons', 'Rebel starship', show=Y)
add('Imperial starship', S, noicon('Dark'), 'icons', 'Imperial starship', show=Y)
for n, pg in (('Independent', 'Independent Starship'), ('Republic', 'Republic'), ('Trade Federation', 'Trade Federation'), ('Separatist', 'Separatist'), ('Clone Army', 'Clone Army'), ('Resistance', 'Resistance (icon)'), ('First Order', 'First Order')):
    add(n, ('Starship', 'Vehicle'), icon_ev(n), 'icons', pg, section='Starships and vehicles')
for n in SQ: add(n + ' Squadron', ('Starship', 'Vehicle'), sq_ev(n), 'lore', 'Squadron designation', show=Y, section=n + ' Squadron')
add('bomber', S, word_ev(r'\bB-wing|TIE/sa\b', titles=False), 'model', 'Bomber', show=Y)
add('snub fighter', S, word_ev(r'\b[ABXY]-wing|\bZ-95', titles=False), 'model', 'Snub fighter', show=Y)
add('ship-docking capability', S, dock_ev, 'game_text', 'Ship-docking capability', show=lambda c: sub(c) != 'Capital')
for n, rx, pg in (('freighter', r'\bfreighter', 'Freighter'), ('cruiser', r'\bcruiser', 'Cruiser'), ('corvette', r'\bcorvette', 'Corvette'), ('dreadnaught', r'\bdreadnaught', 'Dreadnaught'), ('Star Destroyer', r'\bstar destroyer', 'Star Destroyer'), ('TIE', r'\bTIEs?\b', 'TIE')):
    add(n, S, word_ev(rx), 'model', pg, show=noclass(rx))
add('transport', S, ruled(MT, word_ev(r'\btransport')), 'model', 'Transport (group)', show=noclass(r'\btransport'))
add('Medium Transport', S, ruled(MT, word_ev(r'\bmedium transport')), 'model', 'Transport (group)', show=noclass(r'\bmedium transport'), section='Medium Transports')
add('enclosed', V, lore_ev(r'\benclosed\b'), 'lore', 'Enclosed vehicle', show=Y)
for n, rx in (('speeder', r'speeders?\b'), ('swoop', r'\bswoop'), ('skiff', r'\bskiff'), ('sandcrawler', r'\bsandcrawler'), ('bantha', r'\bbantha'), ('dewback', r'\bdewback'), ('cloud car', r'\bcloud car')):
    add(n, V, word_ev(rx), 'model', 'Vehicle group', show=noclass(rx), section=n[0].upper() + n[1:] + 's')
add('selective', K, selective_ev, 'icons', 'Selective Creature', show=lambda c: norm(c['title']) == 'One-Arm', section='Selective creatures')
add('parasite', K, parasite_ev, 'game_text', 'Parasite', show=Y)
add('wampa', K, ruled({'One-Arm': AR}, word_ev(r'\bwampa')), 'model', 'Creature', show=lambda c: 'wampa' not in norm(c['title']).lower(), section='Wampas')
def has(c, f): return bool(cls(c)) if f == 'model' else bool(c.get(f) or (c.get('language') and c.get('printed_' + f)))
def decide(fk, g):
    '''{page: (field, words)} for the pages of one family that are in the group'''
    l = [c for c in SF.get(fk, []) if c['type'] in g.types]
    ev = {c['page']: g.fn(c) for c in l}
    yes = {p: e[0] for p, e in ev.items() if e}
    src = {}
    for c in l:                                        # the page lacks the deciding field: own set, then family
        if has(c, g.field): continue
        mates = [m for m in l if m is not c and m.get('set') == c.get('set') and has(m, g.field)] or [m for m in l if m is not c and has(m, g.field)]
        if not mates: continue
        e = ev[mates[0]['page']]
        if g.key.endswith('starship') or not ev[c['page']]:
            yes.pop(c['page'], None)
            if e: yes[c['page']] = e[0]; src[c['page']] = mates[0]['page']
    for c in LANG.get(fk, []):
        if c.get('type') not in g.types or not l: continue
        if c['language'] == 'ja':
            if l[0]['page'] in yes: yes[c['page']] = yes[l[0]['page']]; src[c['page']] = l[0]['page']
        else:
            e = g.fn(c) if has(c, g.field) else ([yes[l[0]['page']]] if l[0]['page'] in yes else [])
            if e: yes[c['page']] = e[0]
    return yes, src
def build():
    M = {k: {} for k in GR}; SRC = {}
    for k, g in GR.items():
        for fk in SF:
            y, s = decide(fk, g)
            if y: M[k][fk] = y
            for p, q in s.items(): SRC[(k, p)] = q
    return M, SRC
PG = {c['page']: c for c in ALL}
def values(M):
    '''infobox values per page, in display order'''
    o = collections.defaultdict(list)
    for k, g in GR.items():
        if not g.show: continue
        for fk, y in M[k].items():
            for p in y:
                if g.show(PG[p]): o[p].append(g.label)
    for p, v in o.items():
        if 'Medium Transport' in v and 'transport' in v: v.remove('transport')
    return o
if __name__ == '__main__':
    M, SRC = build(); O = values(M)
    for k in GR: print(k, 'families', len(M[k]), 'pages', sum(map(len, M[k].values())))
    print('infobox pages', len(O), collections.Counter(map(len, O.values())), [p for p, v in O.items() if len(v) > 4][:10])
    print('inherited', len(SRC))
