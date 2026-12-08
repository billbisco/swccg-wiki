'''Fetch the lookup files the generator needs into RS_DATA (run after dump.py):
famorder.json (Template:Card versions/* member order), setpage.json ({{Set page}} targets), persona_members.json
(Template:Card persona/data buckets). swccg-guild/work#1536.'''
import sys, os, json, re, collections, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
A = "https://swccg.com/wiki/api.php"
def q(**k):
    k['format'] = 'json'
    return json.load(urllib.request.urlopen(urllib.request.Request(A, data=urllib.parse.urlencode(k).encode()), timeout=120))
loc = [c for c in C if c.get('type') in ('Location', 'Starship', 'Vehicle')]
tpls = sorted({famkey(c) for c in loc if famkey(c)})
order = {}
for i in range(0, len(tpls), 50):
    r = q(action='query', prop='revisions', rvprop='content', rvslots='main', titles='|'.join('Template:Card versions/' + t for t in tpls[i:i + 50]))
    for pg in r['query']['pages'].values():
        if 'revisions' in pg:
            order[pg['title'].split('/', 1)[1]] = [re.sub(r'\s+', ' ', x.strip()) for x in re.findall(r'Card version link\|page=([^|}]+)', pg['revisions'][0]['slots']['main']['*'])]
json.dump(order, open(os.path.join(DATA, 'famorder.json'), 'w'), indent=0, ensure_ascii=False)
S = sorted({c.get('set') for c in loc} - {None})
r = q(action='expandtemplates', prop='wikitext', text='\n'.join(f'{s}=>{{{{Set page|{s}}}}}' for s in S))
json.dump(dict(l.split('=>') for l in r['expandtemplates']['wikitext'].split('\n')), open(os.path.join(DATA, 'setpage.json'), 'w'), indent=0)
L = [chr(i) for i in range(65, 91)] + ['0']
r = q(action='query', prop='revisions', rvprop='content', rvslots='main', titles='|'.join('Template:Card persona/data/' + l for l in L))
mem = collections.defaultdict(list)
for pg in r['query']['pages'].values():
    if 'revisions' not in pg: continue
    keys = []
    for line in pg['revisions'][0]['slots']['main']['*'].split('\n'):
        m = re.match(r'^\|([^=]*?)(=\{\{Card persona row\|(.*?)\}\})?$', line)
        if not m: continue
        keys.append(m.group(1))
        if m.group(3):
            for p in m.group(3).split('|'): mem[p].extend(keys)
            keys = []
json.dump(mem, open(os.path.join(DATA, 'persona_members.json'), 'w'), indent=0)
print('famorder', len(order), 'sets', len(S), 'personas', len(mem))
