"""Stage 6: compact files for a browser (web/). See SCHEMA.md, "Browser files"."""
import json,gzip,os,re,shutil,datetime,zlib
from cards import D,CARD,B
W=B+'web/';shutil.rmtree(W,ignore_errors=True);os.makedirs(W)
DL=sorted(D,key=lambda d:(d['date'] or '',d['id']),reverse=True)
class T(dict):
    def __call__(s,v):return -1 if v is None else s.setdefault(v,len(s))
pl,ev,fo,so,st,et,sg=T(),T(),T(),T(),T(),T(),T()
def names(t):return list(t)
cards=sorted({c[0] for d in D for c in d['cards']+d['outside'] if c[0]}|{d['starting']['page'] for d in D if d['starting'] and d['starting']['page']});CI={c:i for i,c in enumerate(cards)}
rows=[]
for d in DL:
    p=[pl(x['name'] if x['page'] in(None,x['name']) else x['name']+'|'+x['page']) for x in d['players']]
    e=d['event'];rows.append([d['id'],d['page'],p,ev(None if not e else e['name']+('|'+d['event_type'])),d['date'],d['year'],fo((d['format'] or {}).get('name')),{'Light':0,'Dark':1}.get(d['side'],-1),sg(d['stage']),d['finish'] or 0,d['rank_max'] or 0,st(d['strategy']),0 if d['title'] in(None,d['strategy']) else d['title'],d['total'],1 if d['complete'] else 0,1 if d['gemp'] else 0,so(d['source'])])
built=datetime.date.today().isoformat()
def dump(n,o):
    b=json.dumps(o,ensure_ascii=False,separators=(',',':')).encode();open(W+n,'wb').write(b);return len(b),len(gzip.compress(b,9))
SZ={}
SZ['decks.json']=dump('decks.json',dict(v=1,built=built,fields=['id','page','players','event','date','year','format','side','stage','finish','rank_max','strategy','title','total','complete','has_gemp_file','source'],players=names(pl),events=names(ev),formats=names(fo),stages=names(sg),strategies=names(st),sources=names(so),sides=['Light','Dark'],decks=rows))
fam=T()
SZ['cards.json']=dump('cards.json',dict(v=1,built=built,cards=cards,family=[fam(CARD[c]['fam']) for c in cards]))
# deck -> cards, 200 decks a file, in the order of decks.json
SH=200
for k in range(0,len(DL),SH):
    o=[]
    for d in DL[k:k+SH]:
        L=[]
        for part in('cards','outside'):
            g=[]
            for c in d[part]:
                if not g or g[-1][0]!=c[2]:g.append([c[2],[]])
                g[-1][1].append([CI[c[0]] if c[0] else c[3],c[1]] if c[1]!=1 or not c[0] else CI[c[0]])
            L.append(g)
        o.append([d['id'],L[0],L[1],d['gemp'] or 0])
    n='lists-%d.json'%(k//SH);SZ[n]=dump(n,o)
# card -> decks (positions in decks.json, stored as gaps), 64 files by card number modulo 64
pos={d['id']:i for i,d in enumerate(DL)};inv={}
for d in D:
    for c in {c[0] for c in d['cards']+d['outside'] if c[0]}:inv.setdefault(CI[c],[]).append(pos[d['id']])
for m in range(64):
    o={}
    for c in range(m,len(cards),64):
        l=sorted(inv.get(c,[]));o[c]=[b-a for a,b in zip([0]+l,l)]
    n='with-%d.json'%m;SZ[n]=dump(n,o)
g=lambda pre:[v for k,v in SZ.items() if k.startswith(pre)]
for pre in('decks.json','cards.json','lists-','with-'):
    v=g(pre);print(pre,'files',len(v),'raw',sum(x[0] for x in v),'gzip',sum(x[1] for x in v),'largest gzip',max(x[1] for x in v))
