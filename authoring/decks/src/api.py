import json,time,urllib.request,urllib.parse,sys
API='https://swccg.com/wiki/api.php';_t=[0]
def call(post=True,**q):
    q=dict(q,format='json',formatversion=2,maxlag=5);
    for a in range(8):
        w=1.05-(time.time()-_t[0])
        if w>0: time.sleep(w)
        _t[0]=time.time()
        try:
            r=urllib.request.Request(API,data=urllib.parse.urlencode(q).encode(),headers={'User-Agent':'swccg-wiki-reader/1.0'})
            d=json.load(urllib.request.urlopen(r,timeout=90))
            if 'error' in d: raise Exception(d['error'])
            return d
        except Exception as e: print('retry',a,str(e)[:200],flush=True); time.sleep(4*(a+1))
    raise SystemExit('api failed')
def titles(T,**q):
    """yield (batch, result) for title lists, 50 at a time"""
    T=list(T)
    for i in range(0,len(T),50): yield T[i:i+50],call(action='query',titles='|'.join(T[i:i+50]),**q)
