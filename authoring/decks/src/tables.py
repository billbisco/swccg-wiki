"""Rows of wikitext tables that link decklist pages: (deck page, heading path, headers, row cells, table index)"""
import re
from parse import strip,links,plain
def cells(line):
    s=line[1:]
    # protect || and | inside links / templates
    out=[];buf='';d=0;i=0
    while i<len(s):
        two=s[i:i+2]
        if two in('[[','{{'):d+=1;buf+=two;i+=2;continue
        if two in(']]','}}'):d=max(0,d-1);buf+=two;i+=2;continue
        if d==0 and (two=='||' or (two=='!!' and line[0]=='!')):out.append(buf);buf='';i+=2;continue
        buf+=s[i];i+=1
    out.append(buf)
    r=[]
    for c in out:
        m=re.match(r'^((?:[^\[{|]|\{\{[^}]*\}\})*?)\|(?!\|)(.*)$',c,re.S)
        att=''
        if m and re.search(r'=',m[1]): att,c=m[1],m[2]
        rs=re.search(r'rowspan="?(\d+)',att);cs=re.search(r'colspan="?(\d+)',att)
        r.append((c.strip(),int(rs[1]) if rs else 1,int(cs[1]) if cs else 1))
    return r
def tables(text):
    t=strip(text);head={};cur=None
    for l in t.split('\n'):
        m=re.match(r'^(={2,6})\s*(.*?)\s*\1\s*$',l)
        if m:
            n=len(m[1]);head={k:v for k,v in head.items() if k<n};head[n]=plain(m[2]);continue
        if l.startswith('{|'):cur={'h':[head[k] for k in sorted(head)],'rows':[],'span':{}, 'row':None};continue
        if cur is None: continue
        if l.startswith('|}'):
            if cur['row']:cur['rows'].append(cur['row'])
            yield cur['h'],[fill for fill in expand(cur['rows'])];cur=None;continue
        if l.startswith('|-') :
            if cur['row']:cur['rows'].append(cur['row'])
            cur['row']=None;continue
        if l.startswith('|') or l.startswith('!'):
            if cur['row'] is None:cur['row']=[]
            cur['row']+= [(l[0],)+c for c in cells(l)];continue
        if cur['row']: 
            k=list(cur['row'][-1]);k[1]+='\n'+l;cur['row'][-1]=tuple(k)
def expand(rows):
    pend={}
    for r in rows:
        o=[];q=list(r)
        while q or any(i in pend for i in range(len(o),len(o)+1)):
            i=len(o)
            if i in pend:
                c,n=pend[i];o.append(c)
                if n<=1:del pend[i]
                else:pend[i]=(c,n-1)
                continue
            k,c,rs,cs=q.pop(0)
            for j in range(cs):
                if rs>1:pend[len(o)]=((k,c),rs-1)
                o.append((k,c))
        yield o
def deckrows(text,isdeck):
    for h,rows in tables(text):
        hdr=None
        for r in rows:
            if all(k=='!' for k,_ in r) and len(r)>1: hdr=[plain(c) for _,c in r];continue
            c=[x for _,x in r]
            for i,x in enumerate(c):
                for l in links(x):
                    if isdeck(l[0]): yield l[0],h,hdr,c,i
