import json,urllib.request,urllib.parse,time
_l=[0]
def q(**k):
    k.setdefault('format','json');k.setdefault('formatversion',2)
    w=1.05-(time.time()-_l[0]); 
    if w>0: time.sleep(w)
    r=urllib.request.urlopen(urllib.request.Request('https://swccg.com/wiki/api.php',data=urllib.parse.urlencode(k).encode(),headers={'User-Agent':'swccg-wiki-reader/1.0'}),timeout=60)
    _l[0]=time.time(); return json.load(r)
def get(ts,redir=0):
    o={}
    for i in range(0,len(ts),50):
        k=dict(action='query',prop='revisions',rvprop='content',rvslots='main',titles='|'.join(ts[i:i+50]))
        for p in q(**k)['query']['pages']: o[p['title']]=p['revisions'][0]['slots']['main']['content'] if 'revisions' in p else None
    return o
