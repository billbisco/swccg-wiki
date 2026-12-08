'''Lint characteristic pages (swccg-guild/work#1571). Run dump.py, gemp_kw.py and fetch.py first (they fill CH_DATA).
  python3 lint.py smuggler [Smuggler]
Checks: 1. the live page's generated table equals what card data generates now (a new smuggler card, a page move or a
changed lore shows up here); 2. no red links on the page; 3. cross-check against swccg-gemp and the PC card JSON
(printed as information; known differences are explained on the Talk page); 4. every family whose lore mentions the
word but is left out is in decisions.json "reject". Exit 1 on a problem in 1, 2 or 4.'''
import sys, os, json, re, urllib.request, urllib.parse, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import *
A = "https://swccg.com/wiki/api.php"
def q(**k):
    k['format'] = 'json'
    return json.load(urllib.request.urlopen(urllib.request.Request(A, data=urllib.parse.urlencode(k).encode(), headers={'User-Agent': 'swccg-wiki-reader/1.0'}), timeout=120))
word = sys.argv[1]; title = sys.argv[2] if len(sys.argv) > 2 else word[0].upper() + word[1:]
rs, review = rows(word)
want = table(word, rs)
r = q(action='query', prop='revisions', rvprop='content', rvslots='main', titles=title)
pg = list(r['query']['pages'].values())[0]
probs = []
live = pg['revisions'][0]['slots']['main']['*'] if 'revisions' in pg else ''
m = re.search(r'\{\| class="wikitable sortable card-characteristic".*?\n\|\}', live, re.S)
if not m: probs.append(('no generated table on', title))
elif m.group(0).strip() != want.strip():
    a, b = set(m.group(0).split('\n')), set(want.split('\n'))
    probs.append(('table differs', 'add:', sorted(b - a)[:8], 'drop:', sorted(a - b)[:8]))
links = sorted({x.split('|')[0] for x in re.findall(r'\[\[([^\]]+)\]\]', want)})
for i in range(0, len(links), 50):
    rr = q(action='query', titles='|'.join(links[i:i + 50]))
    probs += [('red link', p['title']) for p in rr['query']['pages'].values() if 'missing' in p]
k = cfg(word)
for fk, why in review:
    lore_hit = any(k['rx'].search(clean(c.get('lore'))) for c in FAM[fk])
    if lore_hit and fk not in k['reject']: probs.append(('lore mentions the word but family not listed', fk))
for p in probs: print(*p)
print('rows', len(rs), '| problems', len(probs))
print('--- cross-check (information) ---')
subprocess.call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'crosscheck.py'), word])
sys.exit(1 if probs else 0)
