import sys, os, json, collections
os.environ['LINK_MODE'] = 'species'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from link_core import *
import species
want = collections.defaultdict(list)
for w in WORDS:
    rs, _, _ = species.srows(w)
    for r in rs:
        for c in FAM[r['fam']]:
            if c.get('type') == 'Character' and c.get('set') in r['sets']: want[c['page']].append(w)
out = open(sys.argv[1], 'w'); st = collections.Counter(); sk = collections.Counter()
for p, ws in sorted(want.items()):
    c = P[p]
    fake = '{{Card\n|characteristics=' + (c.get('characteristics') or '') + '\n|lore=' + (c.get('lore') or '') + '\n}}'
    _, done, skip = apply(fake, c, ws)
    for d in done: st[d[1]] += 1
    for s in skip: sk[s[1]] += 1
    out.write(json.dumps(dict(page=p, revid=c['revid'], words=ws), ensure_ascii=False) + '\n')
print('words', len(WORDS), 'pages', len(want), dict(st), dict(sk))
