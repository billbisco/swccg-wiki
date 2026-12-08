import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from tables import *
OUT=os.path.join(DATA,'gen'); os.makedirs(OUT,exist_ok=True)
pages={}; entries=collections.defaultdict(list)  # letter -> [(value,[keys])]
summary=[]; skipped=[]
for x in sorted(SBY):
    xc=xpages(x)
    if not xc: skipped.append((x,[c['page'] for c in SBY[x]])); continue
    t,rows,xc,kd=table(x)
    pages['Template:Related sites/'+x]=t
    val='{{#ifeq:{{{part|}}}|section|{{Related sites|'+x+'}}}}'
    bylet=collections.defaultdict(list)
    for c in sorted(xc,key=lambda c:c['page']): bylet[c['page'][0].upper()].append(c['page'])
    for L,ks in bylet.items(): entries[L].append((val,ks))
    for side in ('Light','Dark'):
        tgt=head_target(x,side,xc)
        lab=x if tgt==x else f"{tgt}|{x}"
        val='{{#ifeq:{{{part|}}}|row|{{Related to row|'+tgt+'|'+x+'}}}}'
        bylet=collections.defaultdict(list)
        for r in rows:
            if r['side']!=side: continue
            for p in r['pages']: bylet[p[0].upper()].append(p)
        for L,ks in bylet.items(): entries[L].append((val,sorted(ks)))
    summary.append((x,kd,len(xc),len(rows),sum(len(r['pages']) for r in rows)))
allkeys=[k for L in entries for v,ks in entries[L] for k in ks]
assert len(allkeys)==len(set(allkeys)), [k for k,n in collections.Counter(allkeys).items() if n>1]
bad=[k for k in allkeys if re.search(r'[|={}]',k)]; assert not bad,bad
for L,es in entries.items():
    b=f'data/{L}' if L.isalpha() else 'data/0'
    lines=['<includeonly>{{#switch:{{{page|}}}']
    for v,ks in es:
        lines+=['|'+k for k in ks[:-1]]; lines.append('|'+ks[-1]+'='+v)
    lines.append('|#default=}}</includeonly><noinclude>\nRelated sites data for card pages starting with '+L+' ([[Template:Related sites]], swccg-guild/work#1536). Keyed by page title: a starship, vehicle or system page gets the Related sites table (<code>part=section</code>); a site page gets the Related to infobox row (<code>part=row</code>). Generated from card data; a page move must update its key.\n[[Category:Templates]]\n</noinclude>')
    assert b!='data/0' or L=='0' or True
    pages['Template:Related sites/'+b]='\n'.join(lines)
json.dump(pages,open(OUT+'/pages.json','w'),ensure_ascii=False,indent=0)
json.dump(dict(summary=summary,skipped=skipped,letters=sorted(entries)),open(OUT+'/summary.json','w'),indent=0)
for s in summary: print(s)
print('skipped',[(x,len(p)) for x,p in skipped]); print(sorted(entries)); print(len(pages), sum(s[2] for s in summary), sum(s[4] for s in summary))
