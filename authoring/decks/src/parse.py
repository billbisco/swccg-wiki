"""Stage 1: raw wikitext -> parsed fields exactly as the page gives them (no joins). Writes work/parsed.jsonl"""
import re,json,collections,os
from rd import rd
B=(__import__('os').environ['DECKS_DIR'] + '/')
def strip(t):
    t=re.sub(r'<!--.*?-->','',t,flags=re.S)
    t=re.sub(r'<ref[^>]*/>','',t)
    return re.sub(r'<ref[^>]*>.*?</ref>','',t,flags=re.S)
CL=re.compile(r'\{\{\s*CardLink\s*\|([^{}]*)\}\}')
WL=re.compile(r'(?<!\[)\[\[(?!File:|Media:|Category:|Image:)([^\[\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\](?!\])')
def title(s):
    s=re.sub(r'\s+',' ',s.replace('_',' ')).strip().lstrip(':')
    return s[:1].upper()+s[1:]
def links(s):
    """[(page,label)] in order; CardLink first argument is the page, label= the text"""
    out=[]
    for m in re.finditer(CL.pattern+'|'+WL.pattern,s):
        if m[1] is not None:
            a=m[1].split('|'); lab=[x[6:].strip() for x in a[1:] if x.strip().startswith('label=')]
            out.append((title(a[0]),(lab[0] if lab else a[0].strip()),m.start(),m.end()))
        else: out.append((title(m[2]),(m[3] or m[2]).strip(),m.start(),m.end()))
    return out
def plain(s):
    s=CL.sub(lambda m: links(m[0])[0][1],s); s=WL.sub(lambda m:(m[2] or m[1]),s)
    s=re.sub(r'\[https?://\S+ ([^\]]*)\]',r'\1',s); s=re.sub(r"'{2,}|<[^>]+>",'',s)
    return re.sub(r'\s+',' ',s.replace('&nbsp;',' ')).strip()
HEAD=re.compile(r'^(={2,6})\s*(.*?)\s*\1\s*$')
def sections(t):
    cur=['',[]];o=[cur]
    for l in t.split('\n'):
        m=HEAD.match(l)
        if m and len(m[1])==2: cur=[m[2],[]];o.append(cur)
        else: cur[1].append(l)
    return o
LISTSEC=('Decklist','Known cards','Decklist (partial)','Deck list')
QTY=re.compile(r'^(\d+)\s*(?:[x×X]\s+|[x×](?=[\[{]))|^(\d+)\s+(?=[\[{])')
ALSO=re.compile(r'The post also lists (.*?), which match(?:es)? no known card',re.S)
def cards(lines):
    main,out,bad,notes=[],[],[],[]
    outside=False;grp=None
    for l in lines:
        s=l.strip()
        m=HEAD.match(s)
        if m:
            h=plain(m[2])
            if re.match(r'Outside the deck|Defensive Shields?$|Additional cards',h): outside=True
            elif not outside or len(m[1])==3: outside=False
            grp=h;continue
        m=re.match(r"^'''(.+?)'''(.*)$",s)
        if m and not s.startswith("'''This decklist"):
            grp=plain(m[1]).rstrip(':');continue
        if re.match(r'^[*#:]',s):
            b=re.sub(r'^[*#:]+\s*','',s)
            mm=re.match(r"^'''([^']+(?:'[^']+)*)'''\s*$",b)
            if mm and not links(b): grp=plain(mm[1]);continue      # bold sub-label
            q=QTY.match(b);n=int(q[1] or q[2]) if q else 1
            rest=b[q.end():] if q else b
            L=links(rest)
            nn=re.match(r'^(\d+) cards:',b)
            if nn and grp=='Not known': bad.append(('not-known',int(nn[1]),b));continue
            if L and L[0][2]<=4 : e=[L[0][0],n,grp,L[0][1]]
            else: e=[None,n,grp,plain(rest)]
            if len(L)>1: notes.append(('multi',s))
            tail=plain(rest[L[0][3]:]) if L else ''
            if tail and not tail.startswith('('): notes.append(('tail',s))
            if L and L[0][2]>4: notes.append(('late-link',s))
            if e[0] is None and not e[3]: continue
            (out if outside else main).append(e);continue
        for a in ALSO.finditer(s):
            for x in re.split(r', (?=\d+x )',a[1]):
                q=re.match(r'(\d+)x\s*(.*)',x)
                if q: main.append([None,int(q[1]),'Not identified',plain(q[2])])
    return main,out,bad,notes
def parse(r):
    t=strip(r['text']); S=sections(t)
    d=dict(page=r['page'],revid=r['revid'])
    d['cats']=[c.strip() for c in re.findall(r'\[\[Category:([^\]|]+)',t)]
    info=collections.OrderedDict()
    for h,ls in S:
        if h.lower()=='deck info':
            for l in ls:
                m=re.match(r"^\*+\s*'''(.+?)'''\s*:?\s*(.*)$",l.strip())
                if m:
                    k=plain(m[1]).rstrip(': ').strip(); info.setdefault(k,m[2].strip())
    d['info']=info; d['has_info']=any(h.lower()=='deck info' for h,_ in S)
    d['lead']='\n'.join(S[0][1]).strip()[:1500]
    ls=[x for h,l in S if h in LISTSEC for x in l+['']]
    d['known_only']=any(h=='Known cards' for h,_ in S)
    d['has_list']=any(h in LISTSEC for h,_ in S)
    d['heads']=[h for h,_ in S if h]
    d['main'],d['outside'],d['bad'],d['notes']=cards(ls)
    d['listtext']=plain(' '.join(x for x in ls if x and not re.match(r"^[*#:|{'=<]",x.strip())))[:600]
    d['listtext_b']=' '.join(re.findall(r"^'''This decklist[^\n]*",'\n'.join(ls),re.M))[:300]
    src='\n'.join('\n'.join(l) for h,l in S if h in('Sources','Source','References','External links'))
    d['urls_src']=re.findall(r'https?://[^\s\]|<]+',src)[:12]
    d['urls_all']=re.findall(r'https?://[^\s\]|<]+',r['text'])[:20]
    m=re.search(r'\[\[Media:([^\]|]+)',t); d['gemp']=m[1].strip() if m else None
    d['len']=len(r['text'])
    return d
if __name__=='__main__':
    os.makedirs(B+'work',exist_ok=True); n=0
    with open(B+'work/parsed.jsonl','w') as f:
        for r in rd(): f.write(json.dumps(parse(r),ensure_ascii=False)+'\n');n+=1
    print(n)
