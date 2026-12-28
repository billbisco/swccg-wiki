'''Shared card-data helpers for the Related sites generator and lint (swccg-guild/work#1536).
DATA dir: env RS_DATA (default ./data next to this file): cards.jsonl (dump.py), famorder.json, setpage.json, persona_members.json (fetch.py).'''
import os
DATA=os.environ.get('RS_DATA',os.path.join(os.path.dirname(os.path.abspath(__file__)),'data'))
import json,re,collections
C=[json.loads(l) for l in open(os.path.join(DATA,'cards.jsonl'))]
P={c['page']:c for c in C}
def norm(t): return re.sub(r'\s+',' ',re.sub(r"''+|•|<[^>]+>|\s*\(V\)$","",t or '')).strip()
ALIAS={'Cloud City':'Bespin',"Jabba's Palace":'Tatooine',"Xizor's Palace":'Coruscant',"Maz's Castle":'Takodana','Yavin IV':'Yavin 4'}
def xnames(c):
    t=norm(c.get('title'))
    out=set()
    for part in t.split(' / '):
        out.add(part.strip()); out.add(re.sub(r'\s*\([^()]*\)$','',part.strip()))
    return out
def famkey(c):
    m=re.match(r'\{\{Card versions/(.*?)\}\}',c.get('versions') or '')
    return m.group(1) if m else None
_f=os.path.join(DATA,'famorder.json'); ORD=json.load(open(_f)) if os.path.exists(_f) else {}
def families(pages):
    """group card dicts into families; returns list of lists ordered by famorder"""
    fam=collections.OrderedDict(); bytitle={}
    for c in pages:
        k=famkey(c)
        if k: fam.setdefault(k,[]).append(c); bytitle.setdefault((c.get('title'),c.get('side')),k)
    for c in pages:
        if not famkey(c):
            k=bytitle.get((c.get('title'),c.get('side'))) or ('#'+c['page'])
            fam.setdefault(k,[]).append(c); bytitle.setdefault((c.get('title'),c.get('side')),k)
    out=[]
    for k,l in fam.items():
        o=ORD.get(k,[])
        l.sort(key=lambda c:(o.index(c['page']) if c['page'] in o else 999, len(c['page']), c['page']))
        out.append((k,l))
    return out
def site_prefix(c):
    x=norm(c['title']).split(':')[0].strip(); return ALIAS.get(x,x), x
