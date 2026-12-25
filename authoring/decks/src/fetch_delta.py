"""Refresh raw.jsonl.gz: about 40 requests to list current revisions (500 a request), then only new or changed deck pages. Also drops the
cached ids, redirects, event pages and player pages so that joinfetch.py reads them again."""
import json,gzip,os
from api import call,titles
from rd import rd
B=(__import__('os').environ['DECKS_DIR'] + '/')
R={r['page']:r for r in rd()};cur={};c={}
while 1:
    d=call(action='query',generator='categorymembers',gcmtitle='Category:Decklists',gcmlimit=500,gcmnamespace=0,prop='info',**c)
    for p in d['query']['pages']:cur[p['title']]=p['lastrevid']
    c=d.get('continue')
    if not c:break
need=sorted(t for t,v in cur.items() if t not in R or R[t]['revid']!=v);gone=[t for t in R if t not in cur]
print('pages',len(cur),'changed or new',len(need),'gone',len(gone),flush=True)
for b,d in titles(need,prop='revisions',rvprop='content|ids|timestamp',rvslots='main'):
    for p in d['query']['pages']:
        if 'revisions' in p:
            v=p['revisions'][0];R[p['title']]=dict(page=p['title'],revid=v['revid'],ts=v['timestamp'],text=v['slots']['main']['content'])
for t in gone:del R[t]
with gzip.open(B+'raw.new.gz','wt',encoding='utf-8') as f:
    for t in sorted(R):f.write(json.dumps(R[t],ensure_ascii=False)+'\n')
os.replace(B+'raw.new.gz',B+'raw.jsonl.gz')
for n in('ids','redir','events','players'):
    if os.path.exists(B+'work/%s.json'%n):os.remove(B+'work/%s.json'%n)
