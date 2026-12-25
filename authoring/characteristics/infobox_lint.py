'''Check the live infobox data of character pages against card data.
  python3 dump_wk.py data/wiki_cards.jsonl ; python3 personas.py ; python3 infobox_lint.py     (needs CH_DATA; exit 1 on a problem)
1. every live bucket of Template:Card characteristic/data equals what card data generates now (new, moved or changed
card pages show up here); 2. every card row of the characteristic and species tables has its pages in the data, as a plain
characteristic or as a line that names its condition; 3. every linked page exists (characteristics, species, objectives,
Gender, Droid, Persona, Operatives); 4. every droid has a droid type; 5. no characteristic is shown both as always and as
"With <objective>"; 6. every item of an article's old |characteristics= list is shown by a row, is printed on the page, or
is in lost_ok.json with its reason.
Fix: python3 infobox.py <outdir> and publish the buckets; python3 condpage.py <outdir> for the pages.
LIVE_DIR=<dir> reads bucket_<letter>.wiki files instead of the wiki (to test a build before it is published).'''
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from infobox import *
from extra import *
import inventory
from wkq import q
def live(ts):
    o = {}
    for i in range(0, len(ts), 40):
        r = q(action='query', prop='revisions', rvprop='content', rvslots='main', titles='|'.join(ts[i:i + 40]))
        for p in r['query']['pages'].values(): o[p['title']] = p['revisions'][0]['slots']['main']['*'] if 'revisions' in p else None
    return o
data, why, diff = alldata(); allc = dict(P); allc.update({c['page']: c for c in JP})
B = collections.defaultdict(dict); probs = []
for p, d in data.items():
    if bucket(p) is None: probs.append(('title has no bucket', p)); continue
    B[bucket(p)][p] = row(d)
    twice = set(d['chars']) & {x for _, ws in d['when'] for x in ws}
    if twice: probs.append(('both always and conditional', p, twice))
T = 'Template:Card characteristic/data/'; LET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0'
LD = os.environ.get('LIVE_DIR')
L = {T + b: (open(f, encoding='utf-8').read() if os.path.exists(f) else None) for b in LET for f in [os.path.join(LD, 'bucket_' + b + '.wiki')]} if LD else live([T + b for b in LET])
for b in LET:
    t = L.get(T + b); have = {}
    if t:
        cur = []
        for ln in t.split('<noinclude>')[0].split('\n'):
            m = re.match(r'^\|(.*?)(?:=(\{\{Card characteristic row.*\}\}))?$', ln)
            if not m or m.group(1) == '#default=': continue
            cur.append(m.group(1).replace('{{=}}', '='))
            if m.group(2): have.update({p: m.group(2) for p in cur}); cur = []
    for p in sorted(set(have) | set(B.get(b, {}))):
        if have.get(p) != B.get(b, {}).get(p): probs.append(('differs', p, 'live', have.get(p), 'now', B.get(b, {}).get(p)))
n = 0
def has(p, w): d = data.get(p, {}); return w in d.get('chars', []) + d.get('species', []) or any(w in ws for _, ws in d.get('when', []))
for w, f in [(w, rows) for w in WORDS] + [(w, S.srows) for w in S.ENUM]:
    for r in f(w)[0]:
        n += 1
        if not any(has(c['page'], w) for c in FAM[r['fam']]): probs.append(('table row without infobox data', w, r['head']))
for c in allc.values():
    if c.get('type') == 'Character' and 'Droid' in ftypes(c) and not droid(c): probs.append(('droid without a type', c['page']))
ok = {tuple(x[:2]) for x in json.load(open(os.path.join(HERE, 'lost_ok.json'), encoding='utf-8'))}
for it, p in inventory.lost(data): 
    if (it, p) not in ok: probs.append(('old list item shown nowhere', it, p))
tg = [target(w) for w in WORDS] + sorted({x + ' (species)' for d in data.values() for x in d['species']}) + [o[1] for o in OBJ] + ['Gender', 'Droid', 'Persona', 'Operatives']
probs += [('no page', t) for t, x in live(tg).items() if x is None]
for p in probs: print(*p)
print('pages', len(data), '| table rows', n, '| linked pages', len(tg), '| problems', len(probs))
sys.exit(1 if probs else 0)
