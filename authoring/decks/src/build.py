"""Stage 3: parsed pages + redirects + event and player tables + card data -> decks.jsonl.gz, problems.tsv, cards.json"""
import json,re,collections,gzip,sys,os,calendar
from parse import links,plain,strip
from tables import deckrows,tables
B=(__import__('os').environ['DECKS_DIR'] + '/');K=B+'work/'
R=[json.loads(l) for l in open(K+'parsed.jsonl')]
IDS=json.load(open(K+'ids.json'));RED=json.load(open(K+'redir.json'))
EV=json.load(open(K+'events.json'));PL=json.load(open(K+'players.json'))
CARD={}
for l in open((__import__('os').environ['CH_DATA'] + '/wiki_cards.jsonl')):
    c=json.loads(l);CARD[c['page']]=c
def cside(p):
    s=plain(CARD[p].get('side') or '') if p in CARD else ''
    return 'Dark' if s.startswith('Dark') else 'Light' if s.startswith('Light') else None
ISD={r['page'] for r in R if r['has_info']}
pnames={x['to'] for x in PL.values() if x}
def to(P,t):
    x=P.get(t);return x['to'] if x else None
# ---------------------------------------------------------------- dates
MON={m.lower():i for i,m in enumerate(calendar.month_name) if m};MON.update({m.lower():i for i,m in enumerate(calendar.month_abbr) if m})
MR='('+'|'.join(sorted(MON,key=len,reverse=True))+r')\.?'
def date(s):
    """First date in a text, as exact as it is: YYYY-MM-DD / YYYY-MM / YYYY. A range gives its first day."""
    s=re.sub(r'\{\{.*','',plain(s or ''))
    f=lambda y,m=None,d=None:'%04d'%int(y)+('-%02d'%m if m else '')+('-%02d'%int(d) if d else '')
    m=re.search(r'\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b',s)
    if m:
        y=int(m[3]);y+=0 if y>99 else (1900 if y>80 else 2000)
        if int(m[1])<=12:return f(y,int(m[1]),m[2])
    m=re.search(r'\b((?:19|20)\d\d)-(\d\d)-(\d\d)\b',s)
    if m:return m[0]
    y=re.search(r'\b(?:19[89]\d|20[0-4]\d)\b',s)
    if not y:return None
    # first day-month mention before the first year: "8–11 October 2009", "31 October – 3 November 2002", "7–8 and 15 March 2009"
    h=s[:y.end()]
    if re.search(r'before|between|after|scheduled',s[:y.end()+30],re.I):
        m=re.search(MR+r'[\s,]*$',s[:y.start()],re.I)
        return f(y[0])
    m=re.search(r'\b(\d{1,2})(?:st|nd|rd|th)?(?:\s*(?:[–-]|and|&)\s*\d{1,2})*\s+'+MR,h,re.I)
    yy=int(y[0])
    if m:
        # a range crossing New Year states the first year itself, otherwise the first year found is right
        return f(yy,MON[m[2].lower()],m[1])
    m=re.search(MR+r'\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(?:[–-]\s*\d{1,2},?\s*)?$',s[:y.start()],re.I)
    if m:return f(yy,MON[m[1].lower()],m[2])
    m=re.search(r'\b'+MR+r'(?=[\s–\-,]|$)',s[:y.start()],re.I)
    if m:return f(yy,MON[m[1].lower()])
    return f(yy)
def place(s):
    """(rank, rank_max) of a finish text"""
    s=plain(s or '').lstrip('#').strip().replace('–','-')
    m=re.match(r'^(\d{1,3})(?:st|nd|rd|th)?\s*(?:of \d+|\((?:winner|open|dpc|\d+-\d+)\)|, .*|;.*)?$',s,re.I)
    if m:n=int(m[1]);return n,n
    m=re.match(r'^(\d{1,3})(?:st|nd|rd|th)?-(\d{1,3})(st|nd|rd|th)?$',s)
    if m and int(m[1])<int(m[2]) and (m[3] or int(m[1])>2): return None,int(m[2])
    m=re.match(r'^top (\d+)$',s,re.I)
    if m:return None,int(m[1])
    if re.match(r'^(winner|champion|won finals)$',s,re.I):return 1,1
    if re.match(r'^(finalist|runner-up|lost finals)$',s,re.I):return 2,2
    return None,None
# ---------------------------------------------------------------- event pages
def infob(t):
    d={}
    for m in re.finditer(r'^! *([^|!\n]+)\n\| *(.*)$',t,re.M):d.setdefault(m[1].strip(),m[2])
    for m in re.finditer(r"^\* *'''([^':]+):?''':? *(.*)$",t,re.M):d.setdefault(m[1].strip(),m[2])
    return d
EI={};LEG={};seen=set()
for t,x in EV.items():
    if not x or not x['text'] or x['to'] in seen or x['to'] in pnames:continue
    seen.add(x['to']);tx=strip(x['text']);d=infob(tx)
    raw=lambda k:[l[0] for l in links(d.get(k,''))]
    ch=raw('Champion') or raw('Winner');ru=raw('Runner-up')
    if len(ch)!=1 or len(plain(d.get('Champion') or d.get('Winner')))>60:ch=[]
    if len(ru)!=1:ru=[]
    fm=[l[0] for l in links(d.get('Format','')+d.get('Environment',''))]
    EI[x['to']]=dict(date=date(d.get('Dates') or d.get('Date')),champ=to(PL,ch[0]) or ch[0] if ch else None,run=to(PL,ru[0]) or ru[0] if ru else None)
    for h,rows in tables(x['text']):           # hub pages: one row per regional, with its own date and winner
        hd=None
        for r in rows:
            c=[plain(y) for _,y in r]
            if all(k=='!' for k,_ in r):hd=c;continue
            if hd and 'Event' in hd and 'Date' in hd and 'Winner' in hd and len(c)==len(hd):
                w=links(r[hd.index('Winner')][1])
                LEG[(x['to'],c[hd.index('Event')])]=(date(r[hd.index('Date')][1]),(to(PL,w[0][0]) or w[0][0]) if len(w)==1 else None)
def etype(t):
    t=t or ''
    if re.search(r'GEMP|Online|League|Jawa Cup|Outrider Cup|Scavenger',t):return 'online'
    if re.search(r'Retro|Throwback|Reset Beta|Decipher Cards Only',t):return 'retro'
    if re.search(r'World Championship$',t):return 'world'
    if re.search(r'Match Play|Mini Worlds|Grand Prix|Grand Slam|DPC|2K Event|Major|Showdown|Super Open|Melee|Premiere Event|PC20|Qualifier|Winter Classic|Origins|GenCon|DragonCon|MegaCon',t):return 'major'
    if re.search(r'Continental Championship$|European Championship$',t):return 'continental'
    if re.search(r'National|Australian Championship',t):return 'national'
    if re.search(r'Regional',t):return 'regional'
    if re.search(r'State Championship$|Provincial Championship$',t):return 'state'
    if re.search(r'Open|Comic-Con|RamapoCon|RopeCon|DecipherCon|Civil War|Mega Weekend|Tierfon|I-10 Cup|Memorial|Mystic',t):return 'major'
    if re.search(r'tournament|Tournament|Pre-Release',t):return 'local'
    return 'other'
# ---------------------------------------------------------------- table rows that link the deck
FINAL=('Place','Finish','Results','Final Confrontation','Place in heat')
ROW=collections.defaultdict(list)     # deck -> [(kind, title, {header: cell}, headings)]
done=set()
for P,isP in((PL,1),(EV,0)):
    for t,x in P.items():
        if not x or not x['text'] or x['to'] in done:continue
        done.add(x['to']);kind='player' if x['to'] in pnames else 'event'
        for d,h,hd,c,i in deckrows(x['text'],ISD.__contains__):
            if hd and len(hd)>=len(c):
                if hd[i] in('Dark','Light','Decks','Deck','Title','Dark Side','Light Side') or re.match(r'Day \d (Dark|Light)$',hd[i]):
                    ROW[d].append((kind,x['to'],dict(zip(hd,c)),h,hd[i]))
LV=[(r'final confrontation|^finals',6,2),(r'final four|final 4|semifinal|top 4|^r4\b',5,4),(r'top 8|quarterfinal|round of 8|top eight',4,8),(r'^day 3',4,None),(r'round of 16|top 16',3,16),(r'round of 32|top 32',2,32),(r'^day 2|days? 2/3',2,None),(r'round of 64|r64',1,64),(r'day 1|days 1|pod|round 1|heat',1,None)]
SIDEEV=re.compile(r'team|v-card|consolation|drops|holotable|side|wild card',re.I)
def level(s):
    for r,l,n in LV:
        if re.search(r,s or '',re.I):return l,n
    return 0,None
# ---------------------------------------------------------------- fields
def host(u):
    m=re.search(r'web\.archive\.org/web/\d+\w*/(.*)',u)
    if m:u=m[1] if m[1].startswith('http') else 'http://'+m[1]
    m=re.match(r'https?://([^/:]+)(?::\d+)?(/.*)?',u)
    if not m:return None
    h=re.sub(r'^www\d?\.','',m[1].lower());p=m[2] or ''
    if h in('stephenskilton.com','stevetotheizz0.github.io') and 'decktech' in p:return 'decktech.net'
    if h.endswith('swccg.com') and '/snapshots/' in p:
        return {'pc':'starwarsccg.org','forum':'forum.starwarsccg.org'}.get(p.split('/snapshots/')[1].split('/')[0],'swccg.com')
    if h=='res.starwarsccg.org':return h
    return h
FORM={}
RULES={('Sense','Dark'):'Sense (Dark) (Premiere)',('Sense','Light'):'Sense (Light) (Premiere)'}   # Bill, 8 Dec 2026: no set written = Premiere Sense
sys.path.insert(0,__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', '..', 'characteristics'));None
from common import FAM,famkey
norm=lambda t:re.sub(r'[^a-z0-9()]+',' ',t.lower().replace('…','...')).strip()
BYT=collections.defaultdict(list)          # (printed front title, side) -> [(family, page)]
for k,l in FAM.items():
    for c in l:
        s_=cside(c['page'])
        for f in {plain(c.get('title') or ''),plain(c.get('title') or '').split(' / ')[0]}:
            if f:BYT[(norm(f),s_)].append((k,c['page']))
def bytitle(p,side):
    """Page of a dead link: only when the printed title (front title for two-sided cards) belongs to one card family of the deck's side
    and is not a (V) card, whose exact version a title cannot settle."""
    f=p.split(' / ')[0]
    if '(' in f or '(V)' in p:return None
    l=[x for x in BYT.get((norm(f),side),[]) if '/' not in p or CARD[x[1]].get('type')=='Objective']
    return l[0][1] if l and len({k for k,_ in l})==1 else None
def card(e,side,fmt,st):
    p,n,g,lab=e
    if p:
        p=p.split('#')[0].strip()
        if p not in CARD:
            q=RED.get(e[0]) or RED.get(p)
            if q in CARD:p=q
            elif (p,side) in RULES and not (fmt or '').startswith('Episode I'):p=RULES[(p,side)];st['by-rule']+=1
            elif not q and bytitle(p,side):p=bytitle(p,side);st['bt'].append((e[0],p))
            else:st['notcard'].append((p,q));lab=lab or p;p=None
    return [p,n,g,None if lab==p else lab]
def text_side(s):
    a=set(re.findall(r'\[\[(Dark|Light) Side(?: decks)?\s*(?:\|[^\]]*)?\]\]|\b(Dark|Light) Side constructed list',s))
    a={x or y for x,y in a};return a.pop() if len(a)==1 else None
def shown(c):
    """printed name of a card: the label the page shows, else the article's printed title, front side only"""
    s=c[3] or (plain(CARD[c[0]].get('title') or '') if c[0] in CARD else '') or c[0]
    return re.sub(r'\s*/ .*$','',s) or s
# last stage of each event for which decks are known: a place in an earlier day's table is that day's standing, not the finish
TOP=collections.defaultdict(int)
for r in R:
    L=links(r['info'].get('Event',''));m=re.search(r'\bat (\[\[[^\]]*\]\])(?: \(([^()]*)\))?',r['lead'])
    e=(L or (links(m[1]) if m else None) or [(None,)])[0][0];e=to(EV,e) or e
    sg=plain(r['info'].get('Stage','')) or (m and m[2]) or ''
    if e and not SIDEEV.search(sg):
        TOP[e]=max(TOP[e],level(sg)[0])
out=[];prob=[]
for r in R:
    if not r['has_info']:continue
    i=r['info'];d={};fl=[];pg=r['page'];pr=lambda k,x='':prob.append((k,pg,x))
    d['id']=IDS.get(pg);d['page']=pg;d['revid']=r['revid']
    rows=[x for x in ROW.get(pg,[]) if not re.search('related',' '.join(plain(v) for v in x[2].values()))]
    prow=[x for x in rows if x[0]=='player' and 'Event' in x[2]]
    erow=[x for x in rows if x[0]=='event']
    lead=r['lead'].split('\n\n')[0]
    # player
    L=links(i.get('Player',''));pf='deck page'
    if not L and not plain(i.get('Player','')):
        m=re.search(r'(?:list played by|deck by|list|deck) (\[\[[^\]]*\]\])(?: posted| published|,| at| played|\.)',lead)
        L=links(m[1]) if m else []
        if not L:
            L=[l for l in links(lead) if l[0] in pnames and l[0] in PL][:1]
        if not L:
            a={plain(x[2][k]):links(x[2][k]) for x in erow for k in('Player','Author') if k in x[2] and links(x[2][k])}
            if len(a)==1:L=list(a.values())[0][:1]
        if not L:
            m=re.search(r'constructed list ([A-Z][^\[\]]{2,40}?) posted on|list played by ([^\[\]]{2,40}?) at ',lead)
            if m:L=[(None,m[1] or m[2])]
    elif not L:L=[(None,plain(i['Player']))] if plain(i['Player']) not in('—','Unknown','') else []
    d['players']=[{'name':l[1],'page':(to(PL,l[0]) or to(EV,l[0]) or l[0]) if l[0] else None} for l in L]
    # event
    L=links(i.get('Event',''))
    ev=None
    if L:ev=(L[0][1],to(EV,L[0][0]) or L[0][0])
    else:
        m=re.search(r'\bat (\[\[[^\]]*\]\])',lead)
        if m:l=links(m[1])[0];ev=(l[1],to(EV,l[0]) or l[0])
    if ev and not (ev[0] or ev[1]):ev=None
    efrom='deck page' if ev else None
    pe={}
    for x in prow:
        l=links(x[2]['Event'])
        k=re.sub(r'\s*\(.*','',plain(x[2]['Event']))
        pe[(l[0][0] if l else None,l[0][1] if l else k)]=x
    if not ev and pe:
        pe={k:v for k,v in pe.items() if k[0] or k[1]}
        if len(pe)==1:(p,n),x=list(pe.items())[0];ev=(n,p);efrom='player page'
        elif pe:
            b=sorted(pe.items(),key=lambda y:(place(y[1][2].get('Finish'))[1] or 999))
            if place(b[0][1][2].get('Finish'))[1]:(p,n)=b[0][0];ev=(n,p);efrom='player page';pr('note:several-events','; '.join(plain(x[2]['Event']) for x in pe.values()))
    d['event']={'name':ev[1] or ev[0],'page':ev[1]} if ev else None
    et=etype(ev[1] or ev[0]) if ev else 'strategy'
    d['event_type']=et
    stage=plain(i.get('Stage','')) or None
    if not stage:
        m=re.search(r'\bat \[\[[^\]]*\]\] \(([^()]*)\)',lead)
        if m:stage=m[1]
    if stage in('—','-'):stage=None
    if ev and stage in('Published lists','Results','constructed',ev[1],ev[0],re.sub(r'^\d{4} ','',ev[1] or '')):stage=None if stage!='Published lists' else stage
    # date
    ei=EI.get(ev[1] if ev else None,{})
    myrow=[x for x in prow if ev and (ev[1] in [l[0] for l in links(x[2]['Event'])] or ev[0] in plain(x[2]['Event']))]
    leg=None
    if ev and stage:
        for k,v in LEG.items():
            if k[0]==ev[1] and re.sub(r' Regionals?$','',k[1])==stage:leg=v
    cand=[]
    for x in myrow:cand.append((date(x[2].get('Date')),'played','player page'))
    if leg:cand.insert(0,(leg[0],'played','event page'))
    if ei.get('date') and not (et=='regional' and 'Championships' in ev[1]):cand.append((ei['date'],'played','event page'))
    cand=[c for c in cand if c[0]]
    ty=re.match(r'^((?:19|20)\d\d)\b',pg);ey=re.match(r'^((?:19|20)\d\d)\b',(ev[1] or ev[0]) if ev else '')
    pub=[(date(i.get('Published')),'published','deck page')] if i.get('Published') else []
    if not ev:
        for x in rows:
            if 'Date' in x[2] and 'Title' in x[2]:pub.append((date(x[2]['Date']),'published','index page' if x[0]=='event' else 'player page'))
    pub=[c for c in pub if c[0]]
    pick=max(cand,key=lambda c:len(c[0]),default=None) or max(pub,key=lambda c:len(c[0]),default=None)
    cy=[c for c in r['cats'] if re.match(r'^(19|20)\d\d$',c)]
    if not pick and (ey or (ev and ty)):pick=((ey or ty)[1],'played','title')
    if not pick and len(cy)==1:pick=(cy[0],None,'category')
    if not pick and ty:pick=(ty[1],None,'title')
    d['date'],d['date_kind'],d['date_from']=pick or(None,None,None)
    d['year']=int(ey[1]) if ey and pick else int(pick[0][:4]) if pick else None
    if cy and d['year'] and str(d['year']) not in cy and pick:pr('note:year-differs','%s from %s, category %s'%(d['date'],d['date_from'],cy))
    # format
    L=links(i.get('Format',''));t=plain(i.get('Format',''))
    if L:d['format']={'name':L[0][1],'page':RED.get(L[0][0]) or L[0][0]}
    else:d['format']={'name':t,'page':None} if t and t!='—' else None
    if not d['format']:pr('no-format');fl.append('no-format')
    # side
    side=text_side(i.get('Side','')) or (lambda m:m[1] if m else None)(re.match(r'(Dark|Light)\b',plain(i.get('Side',''))));sf='deck info'
    if not side:side=text_side(lead);sf='text'
    if not side:
        m=set(re.findall(r'(?<![\w])(DS|LS)(?![\w])',pg));side={'DS':'Dark','LS':'Light'}[m.pop()] if len(m)==1 else None;sf='title'
    if not side:
        m={c[:-11] for c in r['cats'] if c in('Dark Side decks','Light Side decks')};side=m.pop() if len(m)==1 else None;sf='category'
    st={'by-rule':0,'notcard':[],'bt':[]}
    fm=(d['format'] or {}).get('name')
    main=[card(e,side,fm,st) for e in r['main']];outs=[card(e,side,fm,st) for e in r['outside']]
    cs=collections.Counter()
    for c in main:
        s=cside(c[0]) if c[0] else None
        if s:cs[s]+=c[1]
    if not side and sum(cs.values())>=10 and max(cs.values())/sum(cs.values())>=.9:side=cs.most_common(1)[0][0];sf='cards'
    d['side'],d['side_from']=side,sf if side else None
    if not side:fl.append('no-side');pr('no-side',plain(i.get('Side','')))
    elif sum(cs.values())>=10:
        w=sum(v for k,v in cs.items() if k!=side)
        if w/sum(cs.values())>.5:fl.append('side-conflict');pr('side-conflict','page says %s, %d of %d sided cards are the other side'%(side,w,sum(cs.values())))
        elif w:
            wrong=[c[0] for c in main if c[0] and cside(c[0]) not in(None,side)]
            fl.append('wrong-side-card');pr('wrong-side-card','%s deck links: %s'%(side,'; '.join(wrong[:8])))
    # the event's own name says it already ("2012 SoCal Grand Prix", stage "Grand Prix"), or it is no stage at all
    d['stage']=None if stage=='Published lists' or (stage and ev and (' '+(ev[1] or ev[0])).lower().endswith(' '+stage.lower())) else stage
    # finish
    fin=plain(i.get('Finish','')) or None;ff='deck page'
    if fin in('—','None','not posted'):fin=None
    srank=None
    if not fin:
        for x in erow:
            early=lambda z:any(re.search(r'day \d|round|heat|pod',y,re.I) and 0<level(y)[0]<TOP[ev[1] if ev else None] for y in z)
            for k in FINAL:
                if k in x[2] and place(x[2][k])[0] and early(x[3]):srank=place(x[2][k])[0];continue
                if k in x[2] and place(x[2][k])[1] and k!='Place in heat':fin,ff=plain(x[2][k]),'event table';break
            if fin:break
    lev,reach=level(stage)
    side_ev=bool(stage and SIDEEV.search(stage))
    if not fin and not side_ev:
        for x in erow:
            v=x[2].get('Day 3')
            if v and place(v)[1] and len(plain(v))<4 and ei.get('champ'):fin,ff=plain(v),'event table'
    if not fin and not side_ev:
        for x in myrow:
            v=plain(x[2].get('Finish') or '');nm=plain(x[2]['Event'])
            if re.search(r'\((Day \d|Round|Pods|Days)',nm):
                if place(v)[0]:srank=place(v)[0]
                continue
            if place(v)[1] or re.search(r'\d+[–-]\d+|undefeated',v,re.I):fin,ff=v,'player table';break
    if srank is None:
        for x in erow:
            for k,v in x[2].items():
                if re.match(r'Day [12]$',k) and place(v)[0]:srank=place(v)[0]
    if fin and ff=='player table' and srank and place(fin)[0]==srank and re.match(r'Day \d$',stage or ''):fin=None      # the day's standing, not the finish
    rk,rm=place(fin)
    me={p['page'] for p in d['players']}
    if not rk and not side_ev and me:
        if leg and leg[1] in me:fin,ff,rk,rm=fin or '1st','event page winner',1,1
        elif ev and (lev>=4 or not stage or stage in('Results','Published lists')) and et!='online':
            if ei.get('champ') in me:fin,ff,rk,rm='1st','event page champion',1,1
            elif ei.get('run') in me:fin,ff,rk,rm='2nd','event page runner-up',2,2
    if not rm and reach and not side_ev:rm=reach
    d['finish'],d['rank'],d['rank_max'],d['finish_from']=fin,rk,rm,ff if fin else None
    d['stage_rank']=srank
    # starting card, strategy, title
    sc=links(i.get('Starting Card','') or i.get('Legal objective',''))
    obj=[c for c in main+outs if c[2]=='Objective' and c[0]]
    if sc:c=card([sc[0][0],1,None,sc[0][1]],side,fm,{'by-rule':0,'notcard':[],'bt':[]});d['starting']={'page':c[0],'label':shown(c)}
    elif len({c[0] for c in obj})==1:d['starting']={'page':obj[0][0],'label':shown(obj[0])}
    else:
        t=plain(i.get('Starting Card',''));d['starting']={'page':None,'label':t} if t and t!='—' else None
    sg=plain(i.get('Strategy',''))
    d['strategy']=sg if sg and d['starting'] and sg.lower()==(d['starting']['label'] or '').lower() else None
    if not d['strategy']:
        if sg and len(sg)<=40 and not re.search(r'[.!?]$',sg) and re.match(r'^[A-Z]',sg) and et not in('strategy',) and r['info'].get('Published') is None:d['strategy']=sg
        elif d['starting']:d['strategy']=d['starting']['label']
    ti=plain(i.get('Published title','') or i.get('Deck name','') or i.get('Deck name on the sheet',''))
    d['title']=ti if ti and ti not in('—','-') else None
    d['cards'],d['outside']=main,outs
    d['total']=sum(c[1] for c in main);d['total_outside']=sum(c[1] for c in outs)
    partial=r['known_only'] or bool(r['bad']) or 'incomplete' in (r['listtext_b']+plain(i.get('Decklist',''))).lower()
    d['complete']=not partial and bool(main)
    if not main and not outs:fl.append('no-cards');pr('no-cards',r['listtext'][:120])
    elif partial:fl.append('partial');pr('partial','%d cards known'%d['total'])
    elif d['total']!=60:fl.append('count');pr('count',str(d['total']))
    un=[c for c in main+outs if c[0] is None]
    if un:fl.append('unknown-lines');pr('unknown-lines','%d copies: '%sum(c[1] for c in un)+'; '.join(str(c[3]) for c in un)[:200])
    for p,q in st['notcard']:pr('link-not-card',p+(' -> disambiguation or other page' if q else ' -> no such page'))
    for p,q in st['bt']:pr('note:dead-link-read-by-title',p+' -> '+q)
    if st['by-rule']:pr('note:sense-by-rule','[[Sense]] read as the Premiere card of the deck side')
    if not d['year']:fl.append('no-year');pr('no-year')
    if not d['players']:fl.append('no-player');pr('no-player')
    d['gemp']=r['gemp']
    sl=re.findall(r'https?://[^\s\]|<]+',i.get('Source list','')+' '+i.get('Source','')+' '+i.get('Deck post',''))
    hs=[host(u) for u in sl+r['urls_src']+r['urls_all']];hs=[h for h in hs if h]
    d['source']=hs[0] if hs else ('GEMP' if r['gemp'] and not hs and re.search('GEMP',r['lead']) else None)
    d['flags']=fl
    out.append(d)
out.sort(key=lambda d:d['id'])
with gzip.open(B+'decks.jsonl.gz','wt',encoding='utf-8',compresslevel=9) as f:
    for d in out:f.write(json.dumps(d,ensure_ascii=False,separators=(',',':'))+'\n')
prob.sort()
with open(B+'problems.tsv','w') as f:
    f.write('kind\tpage\tdetail\taddress\n')
    import urllib.parse as u
    for k,p,x in prob:f.write('\t'.join((k,p,re.sub(r'\s+',' ',x),'https://swccg.com/wiki/'+u.quote(p.replace(' ','_'),safe="/:'(),!&")))+'\n')
if __name__=='__main__':
    n=len(out);print('decks',n)
    print('problems',collections.Counter(p[0] for p in prob).most_common(),'pages with any flag',sum(bool(d['flags']) for d in out))
    for k in('id','players','event','date','year','format','side','stage','finish','rank','rank_max','stage_rank','starting','strategy','title','gemp','source'):print(k,sum(bool(d[k]) for d in out),round(100*sum(bool(d[k]) for d in out)/n,1))
    for k in('event_type','date_from','date_kind','side_from','finish_from','source','year'):print(k,collections.Counter(d[k] for d in out).most_common(40))
    print('format',collections.Counter((d['format'] or {}).get('page') for d in out).most_common(70))
    print('date len',collections.Counter(len(d['date'] or '') for d in out))
    et=collections.defaultdict(collections.Counter)
    for d in out:
        if d['event']:et[d['event_type']][d['event']['name']]+=1
    for k,v in et.items():print('\n',k,len(v),[x for x,_ in v.most_common(400)][:400 if k in('other','world','continental','national','major','retro') else 14])
