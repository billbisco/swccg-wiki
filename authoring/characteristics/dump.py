# Usage: python3 dump.py data/wiki_cards.jsonl  (swccg-guild/work#1571)
# Dump infobox fields (incl. lore, game_text, gemp_id) of every page that transcludes Template:Card.
import json, re, sys, time, urllib.parse, urllib.request, os
A = "https://swccg.com/wiki/api.php"
def q(**k):
    k['format'] = 'json'; err=None
    for i in range(6):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(A, data=urllib.parse.urlencode(k).encode(), headers={'User-Agent':'swccg-wiki-reader/1.0'}), timeout=120))
        except Exception as e: err=e; time.sleep(5*(i+1))
    raise err
out = open(sys.argv[1], 'w'); c = {}; n = 0
while True:
    r = q(action='query', generator='embeddedin', geititle='Template:Card', geinamespace=0, geilimit=50, prop='revisions', rvprop='content|ids', rvslots='main', **c)
    for p in r.get('query',{}).get('pages',{}).values():
        n += 1
        if 'revisions' not in p: continue
        t = p['revisions'][0]['slots']['main']['*']
        m0 = re.search(r'\{\{Card\s*\n', t)
        if not m0: continue
        d = {'page': p['title'], 'revid': p['revisions'][0]['revid']}
        for m in re.finditer(r'^\|(\w+)=(.*?)(?=^\|\w+=|^\}\})', t[m0.start():], re.M | re.S):
            if m.group(1) not in d:
                d[m.group(1)] = m.group(2).strip()[:3000]
        hn = re.search(r'\{\{Hatnote\|(.*?)\}\}\n', t)
        if hn: d['_hatnote'] = hn.group(1)[:400]
        out.write(json.dumps(d) + '\n')
    if 'continue' not in r: break
    c = dict(r['continue']); time.sleep(0.2)
    if n % 2000 < 50: print(n, file=sys.stderr, flush=True)
print('done', n, file=sys.stderr)
