'''Check the live Species / Characteristics infobox data against card data (swccg-guild/work#1753).
  python3 dump_wk.py data/wiki_cards.jsonl ; python3 infobox_lint.py     (needs CH_DATA; exit 1 on a problem)
1. every live bucket of Template:Card characteristic/data equals what card data generates now (new, moved or changed
card pages show up here); 2. every card row of the characteristic and species tables has its pages in the data;
3. every linked characteristic and species page exists. Fix: python3 infobox.py <outdir> and publish the buckets.'''
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from infobox import *
from wkq import q
def live(ts):
    o = {}
    for i in range(0, len(ts), 40):
        r = q(action='query', prop='revisions', rvprop='content', rvslots='main', titles='|'.join(ts[i:i + 40]))
        for p in r['query']['pages'].values(): o[p['title']] = p['revisions'][0]['slots']['main']['*'] if 'revisions' in p else None
    return o
chars, spec, why, diff = build(); allc = dict(P); allc.update({c['page']: c for c in JP})
B = collections.defaultdict(dict); probs = []
for p in set(chars) | set(spec):
    sp, ch = spec.get(p, []), chars.get(p, [])
    if bucket(p) is None: probs.append(('title has no bucket', p)); continue
    B[bucket(p)][p] = row(sp, ch, covered(allc[p], sp + ch))
T = 'Template:Card characteristic/data/'
L = live([T + b for b in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0'])
for b in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0':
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
for w in WORDS:
    for r in rows(w)[0]:
        n += 1
        if not any(w in chars.get(c['page'], []) for c in FAM[r['fam']]): probs.append(('table row without infobox data', w, r['head']))
for w in S.ENUM:
    for r in S.srows(w)[0]:
        n += 1
        if not any(w in spec.get(c['page'], []) for c in FAM[r['fam']]): probs.append(('table row without infobox data', w, r['head']))
tg = [target(w) for w in WORDS] + sorted({x + ' (species)' for v in spec.values() for x in v})
probs += [('no page', t) for t, x in live(tg).items() if x is None]
for p in probs: print(*p)
print('pages', len(set(chars) | set(spec)), '| table rows', n, '| linked pages', len(tg), '| problems', len(probs))
sys.exit(1 if probs else 0)
