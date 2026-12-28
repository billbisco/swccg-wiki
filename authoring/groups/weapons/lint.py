'''Check the live group pages and infobox data against card data.  python3 lint.py [weapons only: -w]   exit 1 on a problem
1. every generated table on a live weapon or device group page equals what card data gives now; 2. every live bucket of
Template:Card group/data equals the merged data; 3. every link target of the data exists; 4. every lore mention of a group
word has a decision (python3 groups.py review prints them). Fix: python3 build.py, python3 merge_groups.py <dir>, publish.'''
import sys, os, re, subprocess, json
import build as b, merge_groups as m, groups as g, wk
probs = []
pages = {g.G_[k]['page']: k for k in g.G_ if k != 'DH-17 blaster'}
live = wk.get(sorted(pages))
rx = lambda c: re.compile(r'\{\| class="wikitable sortable ' + c + r'"\n.*?\n\|\}', re.S)
for t, k in pages.items():
    want = b.page(k, b.ROWS[k]); have = live.get(t)
    if have is None: probs.append(('no page', t)); continue
    for c in ('card-group', 'card-group-permanent'):
        x, y = rx(c).search(want), rx(c).search(have)
        if (x and x.group(0)) != (y and y.group(0)): probs.append(('table differs', t, c))
W, S = os.path.join(m.HERE, 'out', 'groups.json'), os.path.join(os.path.dirname(m.HERE), 'ships', 'out', 'groups.json')
d = m.merge([f for f in (W, S) if os.path.exists(f)]); B, odd = m.buckets(d); probs += [('title has no bucket', p) for p in odd]
T = 'Template:Card group/data/'; L = wk.get([T + x for x in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0'])
for x in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0':
    have = (L.get(T + x) or '').strip(); want = m.btext(x, B[x]).strip() if x in B else ''
    if have != want: probs.append(('bucket differs', x))
tg = sorted({t.split('#')[0] for gs in d.values() for _, t in gs} | {'Card groups'})
probs += [('no page', t) for t, v in wk.exist(tg).items() if not v[0]]
r = subprocess.run([sys.executable, os.path.join(g.HERE, 'groups.py'), 'review'], capture_output=True, text=True).stdout.strip()
probs += [('lore without a decision', x) for x in r.split('\n') if x]
for p in probs: print(*p)
print('group pages', len(pages), '| card pages', len(d), '| link targets', len(tg), '| problems', len(probs)); sys.exit(1 if probs else 0)
