'''Check the live Capacity / Permanent pilot infobox data against card data.
  python3 dump_wk.py data/wiki_cards.jsonl ; python3 capacity_lint.py     (needs CH_DATA; exit 1 on a problem)
1. every live bucket of Template:Card capacity/data equals what card data gives now (new, moved or changed pages show up
here); 2. the row template and the dispatcher are the generated ones; 3. every game text could be read.
Fix: python3 capacity.py <outdir> and publish the buckets it lists. Reads the wiki signed out, one request a second.'''
import sys, os, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capacity import *
from api import texts
T = 'Template:Card capacity/data/'
def parse(t):
    '''{page title: row} of one bucket'''
    have, cur = {}, []
    for ln in (t or '').split('<noinclude>')[0].split('\n'):
        m = re.match(r'^\|(.*?)(?:=(\{\{Card capacity row.*\}\}))?$', ln)
        if not m or m.group(1) == '#default=': continue
        cur.append(m.group(1).replace('{{=}}', '='))
        if m.group(2): have.update({p: m.group(2) for p in cur}); cur = []
    return have
def check(live, data, notext, unread):
    B, odd = buckets(data); probs = [('title has no bucket', p) for p in odd] + [('cannot read the game text', *u) for u in unread]
    for b in LETTERS + '0':
        have, now = parse(live.get(T + b)), B.get(b, {})
        probs += [('differs', p, 'live', have.get(p), 'now', now.get(p)) for p in sorted(set(have) | set(now)) if have.get(p) != now.get(p)]
    for t, x in (('Template:Card capacity row', rowtpl()), ('Template:Card capacity/data', dispatch(sorted(B)))):
        if (live.get(t) or '').strip() != x.strip(): probs.append(('template differs from the generator', t))
    return probs
if __name__ == '__main__':
    data, why, notext, unread = build()
    probs = check(texts([T + b for b in LETTERS + '0'] + ['Template:Card capacity row', 'Template:Card capacity/data']), data, notext, unread)
    for p in probs: print(*p)
    print('pages with a row', sum(1 for d in data.values() if row(d)), '| no game text (nothing shown)', len(notext), '| problems', len(probs))
    sys.exit(1 if probs else 0)
