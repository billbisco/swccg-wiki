"""Download every page of Category:Decklists once. Resumable (state.json). 1 request/s."""
import json,gzip,time,urllib.request,urllib.parse,os,sys
B=(__import__('os').environ['DECKS_DIR'] + '/');API='https://swccg.com/wiki/api.php'
st=B+'fetch_state.json';out=B+'raw.jsonl.gz'
cat=sys.argv[1] if len(sys.argv)>1 else 'Category:Decklists'
s=json.load(open(st)) if os.path.exists(st) else {'cont':{},'n':0,'done':False}
base=dict(action='query',format='json',formatversion=2,generator='categorymembers',gcmtitle=cat,gcmlimit=50,gcmnamespace=0,prop='revisions',rvprop='content|ids|timestamp',rvslots='main',maxlag=5)
while not s['done']:
    t=time.time()
    q=dict(base);q.update(s['cont'])
    for a in range(8):
        try:
            r=urllib.request.Request(API+'?'+urllib.parse.urlencode(q),headers={'User-Agent':'swccg-wiki-reader/1.0'})
            d=json.load(urllib.request.urlopen(r,timeout=90))
            if 'error' in d: raise Exception(d['error'])
            break
        except Exception as e:
            print('retry',a,e,flush=True);time.sleep(5*(a+1))
    else: sys.exit('failed')
    with gzip.open(out,'at') as f:
        for p in d.get('query',{}).get('pages',[]):
            if 'revisions' not in p: continue
            v=p['revisions'][0]
            f.write(json.dumps({'page':p['title'],'revid':v['revid'],'ts':v['timestamp'],'text':v['slots']['main']['content']},ensure_ascii=False)+'\n');s['n']+=1
    s['cont']=d.get('continue',{});s['done']='continue' not in d
    json.dump(s,open(st,'w'))
    if s['n']%1000<50: print(s['n'],flush=True)
    time.sleep(max(0,1-(time.time()-t)))
print('done',s['n'])
