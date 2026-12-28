'''Lint for Related sites (swccg-guild/work#1536). Run dump.py, fetch.py first (they fill RS_DATA).
Checks against the live wiki:
 1. every Template:Related sites/<X> table and Template:Related sites/data/<L> bucket equals what card data generates
    (a new site / ship / system page missing from a table or bucket shows up here);
 2. Template:Related sites/data dispatches every bucket letter;
 3. no site page is a key in Template:Card persona/data (sites have a Related to row, not a Persona row);
 4. no red links in the tables or rows.
 --parse N: also parse N sample pages (all with N=0) and check the rendered row / section.
Exit 1 on any problem.'''
import sys, os, json, re, time, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen  # writes DATA/gen/pages.json from card data
from tables import *
A = "https://swccg.com/wiki/api.php"
def q(**k):
    k['format'] = 'json'
    for i in range(5):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(A, data=urllib.parse.urlencode(k).encode()), timeout=120))
        except Exception: time.sleep(5 * (i + 1))
    raise SystemExit('api failed')
def raw(titles):
    out = {}
    for i in range(0, len(titles), 50):
        r = q(action='query', prop='revisions', rvprop='content', rvslots='main', titles='|'.join(titles[i:i + 50]))
        for p in r['query']['pages'].values():
            out[p['title']] = p['revisions'][0]['slots']['main']['*'] if 'revisions' in p else None
    return out
body = lambda t: (t or '').split('<noinclude>')[0].split('</includeonly>')[0].replace('<includeonly>', '').strip()
G = json.load(open(os.path.join(DATA, 'gen', 'pages.json')))
probs = []
live = raw(sorted(G))
for t, v in G.items():
    if live.get(t) is None: probs.append(('missing page', t))
    elif body(live[t]) != body(v):
        a, b = set(body(live[t]).split('\n')), set(body(v).split('\n'))
        probs.append(('differs', t, 'add:', sorted(b - a)[:5], 'drop:', sorted(a - b)[:5]))
disp = raw(['Template:Related sites/data'])['Template:Related sites/data'] or ''
for t in G:
    m = re.match(r'Template:Related sites/data/(\w)$', t)
    if m and not re.search(r'[|]' + m.group(1) + r'[|=]', disp): probs.append(('dispatcher lacks letter', m.group(1)))
pb = raw(['Template:Card persona/data/' + l for l in [chr(i) for i in range(65, 91)] + ['0']])
sitepages = {c['page'] for c in SITES}
for t, v in pb.items():
    for k in re.findall(r'^\|([^=\n]+?)(?:=|$)', v or '', re.M):
        if k in sitepages: probs.append(('site in persona data', t, k))
links = set()
for t, v in G.items():
    links |= {m.split('|')[0] for m in re.findall(r'\[\[([^\]]+)\]\]', body(v)) if not m.startswith(('Template:', 'Category:'))}
    links |= set(re.findall(r'Related to row\|([^|}]+)\|', v))
links = sorted(links)
for i in range(0, len(links), 50):
    r = q(action='query', titles='|'.join(links[i:i + 50]))
    probs += [('red link', p['title']) for p in r['query']['pages'].values() if 'missing' in p]
if '--parse' in sys.argv:
    n = int(sys.argv[sys.argv.index('--parse') + 1])
    S = json.load(open(os.path.join(DATA, 'gen', 'summary.json')))
    exp = {}
    for x in [s[0] for s in S['summary']]:
        for c in xpages(x): exp[c['page']] = ('section', x)
        for r in site_rows(x):
            for p in r['pages']: exp[p] = ('row', x)
    items = sorted(exp.items())
    if n: items = items[::max(1, len(items) // n)][:n]
    for p, (part, x) in items:
        h = q(action='parse', page=p, prop='text', disablelimitreport=1).get('parse', {}).get('text', {}).get('*', '')
        ok = h.count('card-related-sites') == 1 if part == 'section' else ('Related to</a></th>' in h and not re.search(r'>Persona</a></th>', h) if P[p].get('type') == 'Location' and x in ('Executor', 'Blockade Flagship', "Jabba's Sail Barge") else 'Related to</a></th>' in h)
        if not ok: probs.append(('render', p, part, x))
        time.sleep(0.3)
for p in probs: print(*p)
print('problems', len(probs), '| tables/buckets', len(G), '| skipped prefixes (no card):', [x for x, _ in json.load(open(os.path.join(DATA, 'gen', 'summary.json')))['skipped']])
sys.exit(1 if probs else 0)
