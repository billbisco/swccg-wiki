"""guard.py FILE.jsonl  -> compares each {"title","rev","text","summary"[,"allow":[...]]} with the dump text (or new page if rev=0).
Reports what was LOST: refs, wikilinks, files, templates, categories, table rows, external urls, headings. Nonzero losses must be explained.
Import: from guard import losses"""
import re,sys,json,collections
from load import pages
def parts(t):
    t2=re.sub(r'<!--.*?-->','',t,flags=re.S)
    P={}
    P['refs']=collections.Counter(re.sub(r'\s+',' ',x) for x in re.findall(r'<ref[^>/]*>.*?</ref>',t2,re.S))
    P['refnames']=set(re.findall(r'<ref\s+name\s*=\s*"?([^">/]+?)"?\s*/?>',t2))
    P['refuse_undefined']=None
    P['links']=set(re.sub(r'#.*','',x.split('|')[0].split('{{!}}')[0]).strip().replace('_',' ') for x in re.findall(r'\[\[([^\]]+)\]\]',t2))
    P['urls']=set(re.findall(r'https?://[^\s\]|<>}]+',t2))
    P['templates']=collections.Counter(re.findall(r'\{\{([^|{}\n]+)',t2))
    P['cats']=set(re.findall(r'\[\[Category:([^\]|]+)',t2))
    P['rows']=len(re.findall(r'^\|-',t2,re.M))
    P['heads']=[h.strip() for h in re.findall(r'^=+(.*?)=+\s*$',t2,re.M)]
    P['params']=set(re.findall(r'^\|([a-z_0-9]+)\s*=',t2,re.M))
    return P
def losses(old,new):
    a,b=parts(old),parts(new); L={}
    for k in('links','urls','cats','params'):
        d=a[k]-b[k]
        if d: L[k]=sorted(d)
    for k in('refs','templates'):
        d=a[k]-b[k]
        if d: L[k]=[x[:160] for x in d]
    if b['rows']<a['rows']: L['rows']=a['rows']-b['rows']
    d=[h for h in a['heads'] if h not in b['heads']]
    if d: L['heads']=d
    defined=set(re.findall(r'<ref\s+name\s*=\s*"?([^">/]+?)"?\s*>',new)); und=b['refnames']-defined
    und_old=a['refnames']-set(re.findall(r'<ref\s+name\s*=\s*"?([^">/]+?)"?\s*>',old))
    if und-und_old: L['REF_NOW_UNDEFINED']=sorted(und-und_old)
    for o,c in (('{{','}}'),('[[',']]'),('<ref','</ref')):
        if abs(new.count(o)-new.count(c))!=abs(old.count(o)-old.count(c)) and o!='<ref': L['UNBALANCED '+o]=(new.count(o),new.count(c))
    return L
if __name__=='__main__':
    rows=[json.loads(l) for l in open(sys.argv[1],encoding='utf-8')]; want={r['title'] for r in rows}
    old={d['title']:d for d in pages({0,1,4,10,14}) if d['title'] in want}
    tot=collections.Counter(); n=0
    for r in rows:
        o=old.get(r['title'])
        if not o: 
            if r.get('rev'): print('NOT IN DUMP',r['title'])
            continue
        if o['text']==r['text']: tot['unchanged']+=1; continue
        L=losses(o['text'],r['text'])
        for k in L: tot[k]+=1
        if L and n<int((sys.argv+['','40'])[2] or 40): print(r['title'],json.dumps(L,ensure_ascii=False)[:600]); n+=1
    print(len(rows),dict(tot))
