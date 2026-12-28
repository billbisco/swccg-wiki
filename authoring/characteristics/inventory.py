'''Where does each item of the old |characteristics= lists on character pages show now?
  python3 inventory.py <data.json>    counts per item; lost(data) gives the items that no row and no printed text shows'''
import sys, os, json, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rowdata import *
SYN = {'biker scout trooper': 'biker scout', 'rogue squadron': 'rogue squadron pilot', 'astromech & protocol': 'astromech droid', 'astromech & protocol droid': 'astromech droid', 'quara (aqualish)': 'aqualish'}
def word(i): return re.compile(r'(?<!\w)' + re.escape(i) + r"(?:s|'s|’s|s'|es)?(?!\w)", re.I)
def items(c):
    o = []
    for l in re.sub(r'<ref[^>]*/>|<ref[^>]*>.*?</ref>', '', c.get('characteristics') or '', flags=re.S).split('\n'):
        if not l.strip(): continue
        x = norm(re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]', r'\1', l.strip().lstrip('* ')))
        x = re.sub(r'\s*\((?:2023 characteristic rules|title|lore|species stated in lore|species|Rebel subtype.*?)\)', '', x); x = re.sub(r'\s*—.*', '', x)
        o += [x] if l.strip().startswith('*') else [y.strip() for y in re.split(r';|, | and ', x)]
    return [x for x in o if x]
def status(c, it, r):
    low = lambda l: {x.lower() for x in l}
    i = SYN.get(it.lower(), it.lower()); ch = low(r['chars'])
    if i == r['level'].lower(): return 'ability row'
    if i in low(r['species']): return 'species row'
    if i in ch or (i == 'trooper guard' and {'trooper', 'guard'} <= ch): return 'characteristics row'
    if i in low(x for _, g in r['when'] for x in g): return 'objective line'
    if i in low(x for v in r['kinds'].values() for x in v): return 'kind, characteristics row'
    if i in {x.lower() + ' droid' for x in r['droid']} or (i == 'r-unit' and r['runit']) or (i == 'security droid' and 'Security Patrol' in r['droid']): return 'droid type row'
    if i == 'female' and 'female' in r['gender']: return 'gender row'
    if i == 'male': return 'male is the default'
    if i in low(a[0] for a in r['attrs']): return 'attributes row'
    f = [f for f in ('title', 'lore', 'game_text') if word(i).search(own(c, f))]
    return 'dropped, printed on the page (' + f[0].replace('_', ' ') + ')' if f else 'LOST'
EMPTY = dict(species=[], chars=[], when=[], kinds={}, droid=[], runit=False, gender='', attrs=[])
def walk(data):
    for c in ALL:
        if c.get('type') != 'Character' or not c.get('characteristics'): continue
        r = data.get(c['page']) or dict(EMPTY, level=level(c))
        for it in items(c): yield it, c, status(c, it, r)
def lost(data): return sorted((it, c['page']) for it, c, s in walk(data) if s == 'LOST')
if __name__ == '__main__':
    n = collections.defaultdict(collections.Counter)
    for it, c, s in walk(json.load(open(sys.argv[1], encoding='utf-8'))): n[it.lower()][s] += 1
    for k, v in sorted(n.items(), key=lambda x: -sum(x[1].values())): print(sum(v.values()), k, dict(v), sep='\t')
