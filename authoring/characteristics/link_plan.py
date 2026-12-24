import sys, os, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from link_core import *
want = collections.defaultdict(list); rowsn = 0
for w in WORDS:
    rs, _ = rows(w); rowsn += len(rs)
    for r in rs:
        for c in FAM[r['fam']]:
            if c.get('type') in K[w]['types'] and c.get('set') in r['sets']:
                want[c['page']].append(w)
# list entries on pages NOT in the tables (information)
extra = collections.Counter()
for c in C:
    for w in WORDS:
        if w in want.get(c['page'], []): continue
        if link_list(open and ('{{Card\n|characteristics=' + (c.get('characteristics') or '') + '\n}}'), w) not in (None,'already'): extra[(w)] += 1; 
out = open(sys.argv[1], 'w'); stats = collections.Counter(); skips = collections.Counter()
for p, ws in sorted(want.items()):
    c = P[p]
    # simulate on dump fields
    fake = '{{Card\n|characteristics=' + (c.get('characteristics') or '') + '\n|lore=' + (c.get('lore') or '') + '\n}}'
    _, done, skip = apply(fake, c, ws)
    for d in done: stats[d[1]] += 1
    for s in skip: skips[s[1]] += 1
    out.write(json.dumps(dict(page=p, revid=c['revid'], words=ws, sim=[list(d) for d in done], simskip=[list(s) for s in skip]), ensure_ascii=False) + '\n')
print('rows', rowsn, 'pages', len(want), 'pairs', sum(map(len, want.values())), dict(stats), dict(skips))
print('list items on pages outside tables', sum(extra.values()), extra.most_common())
