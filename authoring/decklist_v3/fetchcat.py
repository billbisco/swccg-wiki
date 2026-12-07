import json,sys,time,urllib.request,urllib.parse
API="https://swccg.com/wiki/api.php"
out=open(sys.argv[1],'w')
cont={}
n=0
while True:
    q=dict(action='query',format='json',formatversion=2,generator='categorymembers',gcmtitle='Category:Decklists',
           gcmlimit=50,gcmnamespace=0,prop='revisions',rvprop='ids|content|timestamp',rvslots='main')
    q.update(cont)
    for a in range(5):
        try:
            req=urllib.request.Request(API+'?'+urllib.parse.urlencode(q),headers={'User-Agent':'swccg-wiki-maint/1.0'})
            d=json.load(urllib.request.urlopen(req,timeout=60));break
        except Exception as e:
            print('retry',e,file=sys.stderr);time.sleep(10)
    for p in d.get('query',{}).get('pages',[]):
        r=p['revisions'][0]
        out.write(json.dumps({'t':p['title'],'rev':r['revid'],'ts':r['timestamp'],'text':r['slots']['main']['content']})+'\n');n+=1
    out.flush()
    if 'continue' not in d: break
    cont=d['continue']; time.sleep(0.5)
print('pages',n)
