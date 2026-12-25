"""Stage 4: decks.jsonl.gz + card families -> card-stats.json.gz (one record per card article some deck uses, and per family)"""
import json,gzip,re,collections
B=(__import__('os').environ['DECKS_DIR'] + '/')
D=[json.loads(l) for l in gzip.open(B+'decks.jsonl.gz','rt')]
CARD={};FAMP=collections.defaultdict(list)
for l in open((__import__('os').environ['CH_DATA'] + '/wiki_cards.jsonl')):
    c=json.loads(l);CARD[c['page']]=c
    m=re.match(r'\{\{Card versions/(.*?)\}\}',c.get('versions') or '');c['fam']=m[1] if m else '#'+c['page'];FAMP[c['fam']].append(c['page'])
def isv(p):return '(V)' in p
def stat():return dict(decks=[],copies=0,outside=0)
PG=collections.defaultdict(stat);FM=collections.defaultdict(stat);SM=collections.defaultdict(stat)
for i,d in enumerate(D):
    ct=collections.Counter();main=set()
    for c in d['cards']:
        if c[0]:ct[c[0]]+=c[1];main.add(c[0])
    for c in d['outside']:
        if c[0]:ct[c[0]]+=c[1]
    for S,key in((PG,lambda p:p),(FM,lambda p:CARD[p]['fam']),(SM,lambda p:(CARD[p]['fam'],isv(p)))):
        seen=collections.Counter();mk={key(p) for p in main}
        for p,n in ct.items():seen[key(p)]+=n
        for k,n in seen.items():S[k]['decks'].append(i);S[k]['copies']+=n;S[k]['outside']+=k not in mk
if __name__=='__main__':
    print('pages used',len(PG),'families used',len(FM),'of',len(FAMP),'pages in used families',sum(len(FAMP[f]) for f in FM))
    b=[1,2,5,10,50,100,500,1000,99999]
    for n,S in(('page',PG),('family',FM),('same kind',SM)):
        print(n,[(b[i],sum(b[i]<=len(s['decks'])<b[i+1] for s in S.values())) for i in range(len(b)-1)])
    print('page==family',sum(len(PG[p]['decks'])==len(FM[CARD[p]['fam']]['decks']) for p in PG),'page==kind',sum(len(PG[p]['decks'])==len(SM[(CARD[p]['fam'],isv(p))]['decks']) for p in PG))
    print('top pages',[(p,len(s['decks']),s['outside'],len(FM[CARD[p]['fam']]['decks'])) for p,s in sorted(PG.items(),key=lambda x:-len(x[1]['decks']))[:25]])
    first={};import itertools
    ORD=json.load(open((__import__('os').environ['CH_DATA'] + '/famorder.json')))
    fp={f:(ORD.get(f) or FAMP[f])[0] for f in FAMP}
    print('used pages that are the first of the family',sum(fp[CARD[p]['fam']]==p for p in PG),'families whose first page is unused',sum(fp[f] not in PG for f in FM))
    print([ (f,fp[f],[p for p in FAMP[f] if p in PG][:3]) for f in list(FM) if fp[f] not in PG][:12])
    out={}
    def yr(L):
        y=[D[i]['year'] for i in L if D[i]['year']];return [min(y),max(y)] if y else None
    def fmts(L):return collections.Counter((D[i]['format'] or {}).get('page') or 'not stated' for i in L).most_common()
    def best(L):
        r=[(D[i]['rank_max'],D[i]['event']['name'],D[i]['year'],D[i]['page']) for i in L if D[i]['rank_max'] and D[i]['event']];return sorted(r)[:10]
    for p,s in PG.items():
        f=CARD[p]['fam'];x=FM[f];k=SM[(f,isv(p))]
        out[p]=dict(family=f,decks=len(s['decks']),copies=s['copies'],only_outside=s['outside'],years=yr(s['decks']),same_kind_decks=len(k['decks']),family_decks=len(x['decks']),family_copies=x['copies'],family_years=yr(x['decks']),
          formats=fmts(s['decks']),event_types=dict(collections.Counter(D[i]['event_type'] for i in s['decks'])),best=best(s['decks']),deck_ids=[D[i]['id'] for i in s['decks']])
    json.dump(out,gzip.open(B+'card-stats.json.gz','wt'),ensure_ascii=False,separators=(',',':'))
