"""Stage 2 downloads: page ids, redirect targets of card links outside the dump, event and player page text."""
import json,os,collections,sys
from api import call,titles
B=(__import__('os').environ['DECKS_DIR'] + '/work/')
R=[json.loads(l) for l in open(B+'parsed.jsonl')]
W={json.loads(l)['page'] for l in open((__import__('os').environ['CH_DATA'] + '/wiki_cards.jsonl'))}
from parse import links
def load(n):
    return json.load(open(B+n)) if os.path.exists(B+n) else {}
def save(n,d): json.dump(d,open(B+n,'w'),ensure_ascii=False)
# page ids
ids=load('ids.json')
if len(ids)<len(R):
    c={}
    while 1:
        d=call(action='query',list='categorymembers',cmtitle='Category:Decklists',cmlimit=500,cmnamespace=0,**c)
        for p in d['query']['categorymembers']: ids[p['title']]=p['pageid']
        c=d.get('continue')
        if not c: break
    save('ids.json',ids)
print('ids',len(ids),flush=True)
red=load('redir.json')     # link title -> final title or None (missing)
need=set()
for r in R:
    for e in r['main']+r['outside']:
        if e[0] and e[0] not in W: need.add(e[0])
    for k in('Starting Card','Format'):
        for l in links(r['info'].get(k,''))[:1]:
            if l[0] not in W: need.add(l[0])
need-=set(red);print('redirect checks',len(need),flush=True)
def resolve(b,d):
    q=d['query'];n={x['from']:x['to'] for x in q.get('normalized',[])};rr={x['from']:x['to'] for x in q.get('redirects',[])}
    miss={p['title'] for p in q.get('pages',[]) if p.get('missing') or p.get('invalid')}
    for t in b:
        u=n.get(t,t);h=0
        while u in rr and h<5:u=rr[u];h+=1
        yield t,(None if u in miss else u)
bad='[]{}<>|'
for t in list(need):
    if any(c in t for c in bad) or not t: red[t]=None;need.discard(t)
for b,d in titles(sorted(need),redirects=1,prop='info'):
    for t,u in resolve(b,d): red[t]=u
save('redir.json',red)
def pages(name,want):
    P=load(name); want=[w for w in sorted(want) if w not in P and not any(c in w for c in bad)]
    print(name,len(want),flush=True)
    for b,d in titles(want,redirects=1,prop='revisions',rvprop='content',rvslots='main'):
        tx={p['title']:p['revisions'][0]['slots']['main']['content'] for p in d['query'].get('pages',[]) if 'revisions' in p}
        for t,u in resolve(b,d): P[t]={'to':u,'text':tx.get(u)} if u else None
    save(name,P)
ev,pl=set(),set()
for r in R:
    if not r['has_list'] and not r['has_info']: ev.add(r['page'])
    L=links(r['info'].get('Event',''));ev|={l[0] for l in L}
    L=links(r['info'].get('Player',''));pl|={l[0] for l in L}
    if not(r['info'].get('Event') and r['info'].get('Player')): ev|={l[0] for l in links(r['lead'])}
pages('events.json',ev); pages('players.json',pl); print('done')
