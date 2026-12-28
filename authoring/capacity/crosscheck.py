'''Compare the rows with GEMP's Java blueprints (page's gemp_id, card_uid). python3 crosscheck.py <outdir> <gemp checkout>'''
import sys, re, os, glob, json, collections
from capacity import *
R = sys.argv[2] + '/src/gemp-swccg-cards/src/main/'
def nid(x):
    m = re.match(r'(\d+)_0*(\d+)([A-Za-z]\w*)?(_BACK)?$', (x or '').strip()); return f'{m.group(1)}_{m.group(2)}{m.group(3) or ""}{m.group(4) or ""}' if m else None
J = {}
for f in glob.glob(R + 'java/com/gempukku/swccgo/cards/set*/*/Card*.java'):
    m = re.match(r'Card(\d+)_0*(\d+)(\w*)\.java', os.path.basename(f))
    J[f'{m.group(1)}_{m.group(2)}{m.group(3)}'] = f
MAP = {}
for l in open(R + 'resources/blueprintMapping.txt', encoding='utf-8'):
    if ',' in l and not l.startswith('#'): a, b = l.strip().split(',')[:2]; MAP[nid(a)] = nid(b)
def java(i):
    s = open(J[i], encoding='utf-8').read(); g = {}
    s0 = re.sub(r'/\*.*?\*/|(?<!:)//[^\n]*', '', s, flags=re.S)
    sup = re.search(r'extends Card(\d+)_0*(\d+)(\w*)', s0)
    if sup and nid('_'.join(sup.groups()[:2]) + sup.group(3)) in J: g = java(nid('_'.join(sup.groups()[:2]) + sup.group(3)))
    for k, n, f in re.findall(r'set(Pilot|Passenger|Driver|PilotOrPassenger|Astromech|Vehicle|Starfighter|TIE|CapitalStarship)Capacity\(([\w.]+)(?:, ([^)]+))?\)', s0):
        g[k] = ('U' if 'MAX' in n else int(n), f)
    m = re.search(r'setGameText\((.*?)\);\n', s0, re.S)
    if m: g['text'] = ''.join(re.findall(r'"((?:\\.|[^"\\])*)"', m.group(1))).replace('\\"', '"')
    pp = re.findall(r'AbstractPermanentPilot\(([^)]*)\)', s0) + re.findall(r'new AbstractPermanentAboard\(("DS[^)]*)\)', s0)
    if 'permanentPilotAddsTwoToPower' in s0: pp = pp[:1]
    if pp: g['pp'] = pp
    pa = re.findall(r'AbstractPermanentAstromech\w*\(([^)]*)\)', s0)
    if pa: g['pa'] = pa
    g['cls'] = re.search(r'extends (\w+)', s0).group(1); g['filt'] = re.findall(r'getGameTextValid(Pilot|Driver|Passenger)Filter.*?return ([^;]+);', s0, re.S) or g.get('filt', [])
    return g
def mine(d):
    o = {}
    for l in d.get('cap', []):
        if ', or ' in l: o['Pilot'] = o['Passenger'] = 1; o['choice'] = 1; continue
        m = re.match(r'(\d+|Unlimited) (.*?)(?: \((.*)\))?$', l); n = 'U' if m.group(1) == 'Unlimited' else int(m.group(1)); k = m.group(2)
        if k.startswith(('pilot or', 'pilots or')): k = 'PilotOrPassenger'
        else: k = {'pilot': 'Pilot', 'driver': 'Pilot', 'rider': 'Passenger', 'passenger': 'Passenger', 'astromech': 'Astromech', 'vehicle': 'Vehicle', 'speeder bike': 'Vehicle', 'STAP': 'Vehicle', 'starfighter': 'SF', 'droid starfighter': 'SF', 'TIE': 'SF', 'corvette': 'Capital'}[k.rstrip('s')]
        o[k] = n
    return o
def theirs(g):
    o = {}
    for a, b in (('Pilot', 'Pilot'), ('Driver', 'Pilot'), ('Passenger', 'Passenger'), ('PilotOrPassenger', 'PilotOrPassenger'), ('Astromech', 'Astromech'), ('Vehicle', 'Vehicle'), ('Starfighter', 'SF'), ('TIE', 'SF'), ('CapitalStarship', 'Capital')):
        if a in g and g[a][0]: o[b] = g[a][0]
    return o
def abil(g):
    l = []
    for x in g.get('pp', []):
        n = re.findall(r'(\d+)\s*$', x); l.append(int(n[0]) if n else 0)
    return sum(l), len(l)
if __name__ == '__main__':
    data, why, nt, un = build(); st = collections.Counter(); C = {c['page']: c for c in CARDS}; seen = set()
    for c in CARDS:
        ids = {nid(c.get(f)) for f in ('gemp_id', 'card_uid')} - {None}; hit = set()
        for i in ids:
            j = i if i in J else MAP.get(i)
            if j in J: hit.add(j)
        if not hit: st['no GEMP card'] += 1; continue
        st['compared'] += 1
        for i in hit:
            seen.add(i); g = java(i); d = data.get(c['page'], {}); a, b = mine(d), theirs(g); ch = a.pop('choice', 0)
            if ch: a = {'Passenger': 1, 'PilotOrPassenger': 1}          # TIE Scout: GEMP models the choice this way
            gt = read(text(re.sub(r'\*(?=[A-Z0-9]|\\u)', '•', g.get('text', '')).replace('\\u2022', '•')))
            if a != b: st['capacity differs'] += 1; print('CAP', c['page'], i, g['cls'], '| page', a, '| gemp', b, '| gemp text gives', gt.get('cap'), '| page text gives', d.get('cap'))
            if gt.get('cap') != d.get('cap') : st['cap text differs'] += 1; print('TEXT', c['page'], i, '| page', d.get('cap'), '| gemp text', gt.get('cap'))
            if gt.get('pp') != d.get('pp') or gt.get('pa') != d.get('pa'): st['permanent text differs'] += 1; print('PTEXT', c['page'], i, '| page', d.get('pp'), d.get('pa'), '| gemp text', gt.get('pp'), gt.get('pa'))
            n = re.search(r'ability (\d+)', d.get('pp') or ''); tot, cnt = abil(g)
            if (int(n.group(1)) if n else 0) != tot or bool(d.get('pp')) != bool(cnt) or (cnt > 1) != bool(d.get('pps')): st['permanent pilot differs'] += 1; print('PP', c['page'], i, '| page', d.get('pp'), '| gemp', g.get('pp'))
            if 'only' in ' '.join(d.get('cap', [])) or re.search(r'\((?!First|Trade|suspends)', ' '.join(d.get('cap', []))) or g['filt']: print('COND', c['page'], i, d.get('cap'), g['filt'], {k: v[1] for k, v in g.items() if isinstance(v, tuple) and v[1]})
    for i, f in J.items():
        s = open(f, encoding='utf-8').read()
        if i not in seen and re.search(r'extends Abstract\w*(Vehicle|Starship|Starfighter|Squadron)\b', s): st['GEMP card with no page'] += 1; print('NOPAGE', i, re.search(r'Title\.\w+|"[^"]+"', s[s.find('super('):]).group(0))
    print(dict(st))
