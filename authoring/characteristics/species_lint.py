import sys,os,json,re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from species import *
from wkq import q
idx=json.load(open(sys.argv[1])); ws=sorted(idx); probs=0; n=0
for i in range(0,len(ws),50):
    b=ws[i:i+50]
    r=q(action='query',prop='revisions',rvprop='content',rvslots='main',titles='|'.join(w+' (species)' for w in b))
    live={p['title']:p['revisions'][0]['slots']['main']['*'] for p in r['query']['pages'].values() if 'revisions' in p}
    for w in b:
        k,_,_=srows(w); want=table(w,k); t=live.get(w+' (species)','')
        m=re.search(r'\{\| class="wikitable sortable card-characteristic".*?\n\|\}', t, re.S)
        ok = bool(m) and m.group(0).strip()==want.strip(); n+=1
        if not ok: probs+=1; print('DIFF',w, len(k))
print('species pages',n,'problems',probs)
