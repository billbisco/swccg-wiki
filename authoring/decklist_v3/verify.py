import json, sys, urllib.request, urllib.parse, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import decklist_lint as L
plan = [l.rstrip('\n').split('\t') for l in open(sys.argv[1])]
base = os.path.dirname(sys.argv[1])
res = {'same': 0, 'diff': [], 'lint': {}, 'unflagged': []}
for i in range(0, len(plan), 50):
    ch = plan[i:i + 50]
    q = dict(action='query', format='json', formatversion=2, prop='revisions|flagged', rvprop='content|user|ids', rvslots='main', titles='|'.join(c[0] for c in ch))
    d = json.load(urllib.request.urlopen(urllib.request.Request('https://swccg.com/wiki/api.php', data=urllib.parse.urlencode(q).encode(), headers={'User-Agent': 'swccg-wiki-maint/1.0'})))
    pages = {p['title']: p for p in d['query']['pages']}
    for t, rev, f, s in ch:
        p = pages.get(t); txt = p['revisions'][0]['slots']['main']['content']
        want = open(os.path.join(base, f)).read()
        if txt.rstrip() == want.rstrip(): res['same'] += 1
        else: res['diff'].append((t, p['revisions'][0]['user'], p['revisions'][0]['revid']))
        w = L.lint_decklist(txt, t)
        if w: res['lint'][t] = w
        fl = p.get('flagged')
        if not fl or 'pending_since' in fl: res['unflagged'].append(t)
print(json.dumps({'same': res['same'], 'diff': res['diff'][:20], 'ndiff': len(res['diff']), 'lint_pages': len(res['lint']), 'lint': dict(list(res['lint'].items())[:10]), 'unflagged': res['unflagged'][:10], 'nunflagged': len(res['unflagged'])}, indent=1, ensure_ascii=False))
