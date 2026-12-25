'''Fetch lookup files into CH_DATA (run after dump.py): famorder.json (Template:Card versions/* member order),
setpage.json ({{Set page}} targets) and setdate.json (set page Released/Date rows). swccg-guild/work#1571.'''
import sys, os, json, re, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
A = "https://swccg.com/wiki/api.php"
def q(**k):
    k['format'] = 'json'
    return json.load(urllib.request.urlopen(urllib.request.Request(A, data=urllib.parse.urlencode(k).encode(), headers={'User-Agent': 'swccg-wiki-reader/1.0'}), timeout=120))
tpls = sorted({k for k in FAM if not k.startswith('#') and any(c.get('type') == 'Character' for c in FAM[k])})
order = {}
for i in range(0, len(tpls), 50):
    r = q(action='query', prop='revisions', rvprop='content', rvslots='main', titles='|'.join('Template:Card versions/' + t for t in tpls[i:i + 50]))
    for pg in r['query']['pages'].values():
        if 'revisions' in pg:
            order[pg['title'].split('/', 1)[1]] = [re.sub(r'\s+', ' ', x.strip()) for x in re.findall(r'Card version link\|page=([^|}]+)', pg['revisions'][0]['slots']['main']['*'])]
json.dump(order, open(os.path.join(DATA, 'famorder.json'), 'w'), indent=0, ensure_ascii=False)
S = sorted({c.get('set') for c in C if c.get('set')})
sp = {}
for i in range(0, len(S), 100):
    r = q(action='expandtemplates', prop='wikitext', text='\n'.join(f'{s}=>{{{{Set page|{s}}}}}' for s in S[i:i + 100]))
    sp.update(dict(l.split('=>', 1) for l in r['expandtemplates']['wikitext'].split('\n') if '=>' in l))
json.dump(sp, open(os.path.join(DATA, 'setpage.json'), 'w'), indent=0, ensure_ascii=False)
tg = sorted(set(sp.values())); sd = {}
for i in range(0, len(tg), 50):
    r = q(action='query', prop='revisions', rvprop='content', rvslots='main', redirects=1, titles='|'.join(tg[i:i + 50]))
    red = {d['from']: d['to'] for d in r['query'].get('redirects', [])}
    txt = {p['title']: p['revisions'][0]['slots']['main']['*'] for p in r['query']['pages'].values() if 'revisions' in p}
    for t in tg[i:i + 50]:
        w = txt.get(red.get(t, t), '')
        m = re.search(r'^!\s*(?:Released|Release date|Date)\s*\n\|\s*([^\n]+)', w, re.M) or re.search(r'\|\s*(?:released|release_date)\s*=\s*([^\n]+)', w)
        d = pdate(m.group(1)) if m else None
        if not d:
            m = re.search(r'[Rr]eleased (?:on |in )?([^.]{0,40})', w); d = pdate(m.group(1)) if m else None
        sd[t] = d
json.dump({s: sd.get(sp[s]) for s in sp}, open(os.path.join(DATA, 'setdate.json'), 'w'), indent=0)
print('famorder', len(order), 'sets', len(S), 'set dates', sum(1 for v in sd.values() if v), '/', len(sd))
