import json,sys,time,urllib.request,urllib.parse
U='https://swccg.com/wiki/api.php'
_l=[0]
def api(**k):
    k.update(format='json',formatversion=2)
    d=1.05-(time.time()-_l[0])
    if d>0: time.sleep(d)
    r=urllib.request.Request(U,data=urllib.parse.urlencode(k).encode(),headers={'User-Agent':'swccg-wiki-reader/1.0'})
    x=json.load(urllib.request.urlopen(r,timeout=60)); _l[0]=time.time(); return x
def get(ts):
    o={}
    for i in range(0,len(ts),50):
        q=api(action='query',prop='revisions',rvprop='content|ids',rvslots='main',titles='|'.join(ts[i:i+50]))['query']
        for p in q['pages']: o[p['title']]=None if p.get('missing') else p['revisions'][0]['slots']['main']['content']
    return o
def exist(ts):
    o={}
    for i in range(0,len(ts),50):
        q=api(action='query',prop='info',titles='|'.join(ts[i:i+50]),redirects=1)['query']
        rd={r['from']:r['to'] for r in q.get('redirects',[])}
        ex={p['title']:not p.get('missing') for p in q['pages']}
        for t in ts[i:i+50]: o[t]=(ex.get(rd.get(t,t)),rd.get(t))
    return o
