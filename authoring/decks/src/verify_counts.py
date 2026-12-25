"""Independent check: does not import parse.py or build.py. Counts decks per card straight from raw text with plain string tests:
a deck counts when, between '== Decklist ==' / '== Known cards ==' and the next level-2 heading, a list line starts with a link to the page."""
import gzip,json,re,random
stats=json.load(gzip.open((__import__('os').environ['DECKS_DIR'] + '/card-stats.json.gz'),'rt'))
random.seed(2024);P=random.sample(sorted(stats),20)
raw={}
for l in gzip.open((__import__('os').environ['DECKS_DIR'] + '/raw.jsonl.gz'),'rt'):
    r=json.loads(l);raw[r['page']]=r['text']
body={}
for p,t in raw.items():
    if '== Deck info ==' not in t:continue
    out=[];on=False
    for ln in t.split('\n'):
        if ln.startswith('== ') and not ln.startswith('=== '):on=ln.strip() in('== Decklist ==','== Known cards ==');continue
        if on and ln[:1] in '*#':out.append(ln)
    body[p]=out
bad=0
for c in P:
    a='{{CardLink|'+c;b='[['+c;n=cp=0
    for p,ls in body.items():
        hit=0
        for ln in ls:
            for k,ends in((a,('|','}')),(b,('|',']','#'))):
                i=ln.find(k)
                if i>=0 and ln[i+len(k):i+len(k)+1] in ends:
                    pre=ln[:i].lstrip('*# ');q=re.fullmatch(r'(\d+)\s*[x×]\s*',pre) if pre else None
                    if pre and not q:continue
                    hit=1;cp+=int(q[1]) if q else 1
        n+=hit
    s=stats[c];ok=n==s['decks'] and cp==s['copies'];bad+=not ok
    print('OK ' if ok else 'DIFF',c,'index',s['decks'],s['copies'],'raw',n,cp)
print('differences',bad)
