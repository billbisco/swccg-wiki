"""Check strategy bylines against author pages on a dump (load.pages): python3 stratcheck.py"""
from load import *; import json
A={}; card={}; all_={}
for d in pages({0}):
    all_[d['title']]=d
SEC=re.compile(r'^== *Decipher strategy credits *==\n(.*?)(?=^==|\Z|^\[\[Category)',re.S|re.M)
for t,d in all_.items():
    m=SEC.search(d['text'])
    if m: A[t]=[x.split('|')[0] for l in m.group(1).split('\n') if l.startswith('*') for x in re.findall(r'\[\[([^\]]+)\]\]',l)]
G=json.load(open('groups.json'))           # author -> [[label,[versions]]]
cred=collections.defaultdict(set); un=[]
import csv
for t,d in all_.items():
    m=re.search(r'\n\|strategy=(.*?)(?=\n\|[a-z_0-9]+=|\n\}\}\s*(?:\n|$))',d['text'],re.S)
    if not m: continue
    card[t]=m.group(1)
    L={x.split('{{!}}')[0].split('|')[0] for x in re.findall(r'\[\[([^\]]+)\]\]',m.group(1))}
    for a in A:
        if a in L: cred[a].add(t)
    if not (L&set(A)): un.append(t)
print('strategy pages',len(card),'authors',len(A),'cards listed',sum(map(len,A.values())),'pages with no linked author',len(un))
bad=0
for a,g in G.items():
    exp={v for _,x in g for v in x}; first=[x[0] for _,x in g]
    if sorted(A.get(a,[]))!=sorted(first): bad+=1; print('LIST',a,set(first)^set(A.get(a,[])))
    if exp-cred[a]: bad+=1; print('CARD NOT LINKED',a,sorted(exp-cred[a])[:5])
    for t in A.get(a,[]):
        if t not in all_ or all_[t]['redirect']: bad+=1; print('BADLINK',a,t)
print('differences',bad); open('strategy_unlinked.txt','w').write('\n'.join(un))
by=[(t,re.search(r'\bBy:? [^\n<]{3,60}|From:? [^\n<]{3,40}',card[t])) for t in un]
print(collections.Counter(m.group(0) for _,m in by if m).most_common(20))
