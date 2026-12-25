# resumable dump of Template:Card transclusions (same fields as dump.py) via logged-in wk at pace
import json, re, sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wkq import q
D=sys.argv[1]; st=D+'.cont'
c=json.load(open(st)) if os.path.exists(st) else {}
if c=='DONE': print('already done'); sys.exit()
out=open(D,'a'); t0=time.time(); n=0
while time.time()-t0<150:
    r = q(action='query', generator='embeddedin', geititle='Template:Card', geinamespace=0, geilimit=500, prop='revisions', rvprop='content|ids|timestamp', rvslots='main', **c)
    for p in r.get('query',{}).get('pages',{}).values():
        if 'revisions' not in p: continue
        t = p['revisions'][0]['slots']['main']['*']
        m0 = re.search(r'\{\{Card\s*\n', t)
        if not m0: continue
        n+=1
        d = {'page': p['title'], 'revid': p['revisions'][0]['revid']}
        for m in re.finditer(r'^\|(\w+)=(.*?)(?=^\|\w+=|^\}\})', t[m0.start():], re.M | re.S):
            if m.group(1) not in d: d[m.group(1)] = m.group(2).strip()[:3000]
        hn = re.search(r'\{\{Hatnote\|(.*?)\}\}\n', t)
        if hn: d['_hatnote'] = hn.group(1)[:400]
        out.write(json.dumps(d) + '\n')
    out.flush()
    if 'continue' not in r: json.dump('DONE',open(st,'w')); print('DONE',n); break
    c = dict(r['continue']); json.dump(c,open(st,'w'))
print('wrote',n, c)
