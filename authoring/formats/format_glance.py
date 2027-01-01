#!/usr/bin/env python3
"""The standard part at the top of every page about a GEMP format: {{Format at a glance}}, and the banned or extra cards as pictures.

The line "In short" is the format's description in GEMP (swccgFormats.json), so the wiki and GEMP say the same. What the page already
says with sources (type, who defined it, when, other names) moves from its list into the table. Sets, bans and deck size come from GEMP.

  python3 format_glance.py             write the new texts to glance-new/ and say what changed
  python3 format_glance.py --save      build each again from the live page and save it (wk.py, safe_save.py; account in the environment)
Run again after a change in swccgFormats.json: only the table and the card pictures are written anew.
"""
import json, os, re, sys
import wk, safe_save
F = json.load(open('swccgFormats.json')); G = {}
for f in F:
    if f.get('wiki'): G[f['wiki']] = f
SETS = [(1,'Premiere','Premiere'),(2,'A New Hope Limited','A New Hope'),(3,'Hoth Limited','Hoth'),(4,'Dagobah Limited','Dagobah'),(5,'Cloud City Limited','Cloud City'),(6,"Jabba's Palace Limited","Jabba's Palace"),
        (7,'Special Edition','Special Edition'),(8,'Endor (expansion)','Endor'),(9,'Death Star II (expansion)','Death Star II'),(10,None,'Reflections II'),(11,'Tatooine (expansion)','Tatooine'),(12,'Coruscant (expansion)','Coruscant'),(13,'Reflections III','Reflections III'),(14,'Theed Palace','Theed Palace')]
KIND = [('Decipher',('Decipher-era','Premiere - Decipher sets'),()),('Virtual Modern',(),('open','open_no_episodevii','classic','premiere_set3','playtesting')),('Virtual Legacy',('Premiere - Virtual Block',),('legacy',)),
        ('Virtual Original',('Premiere - Virtual Original',),()),('Sealed and draft',('Sealed','Draft and Cube'),()),('Novelty',('Novelty',),())]
def kind(f):
    return next((k for k,fam,codes in KIND if f['code'] in codes),None) or next((k for k,fam,codes in KIND if f.get('family') in fam),None)
def setlist(f):
    s=f['set']; return ' &middot; '.join(f'[[{p}]]' if p==n else f'[[{p}|{n}]]' if p else n for i,p,n in SETS if i in s)
ALL='Every set Decipher printed, from [[Premiere]] to [[Theed Palace]]'
def cards(f):
    c=f['code']; fam=f.get('family')
    if fam=='Premiere - Decipher sets' and c not in('premiere_reflections_gold','reflections_gold_original'): return setlist(f)+", and the small premium sets of that time"
    if c=='premiere_reflections_gold': return ALL+', and [[Reflections Gold]]'
    if fam=='Premiere - Virtual Original':
        n=int(c[12:]); return ALL+f", and the [[Virtual Sets (2002-2009)|first Virtual Set{'s, 1 to %d'%n if n>1 else ''}]]"
    if fam=='Premiere - Virtual Block': return None
    if c in('open','open_no_episodevii','classic'): return ALL+', and the current [[Virtual Modern|Virtual Sets]]'
    if c in('open_no_virtual','open_no_virtual_m','open_no_shields_no_virtual','classic_no_virtual','classic_no_virtual_m'): return ALL
    if c=='scavenger_premiere_ds2': return setlist(f)
    return None
OUT={'open_no_shields_no_virtual':'[[Defensive Shield]]s. [[Virtual cards]]','classic':'[[Defensive Shield]]s, and cards with the Episode I or [[Maintenance]] icon','classic_no_virtual':'[[Defensive Shield]]s, and cards with the Episode I or [[Maintenance]] icon. [[Virtual cards]]',
 'classic_no_virtual_m':'Cards with the Episode I or [[Maintenance]] icon, except the 14 [[#Also allowed|shown below]]. [[Virtual cards]]','open_no_episodevii':'Cards with the Episode VII icon, [[#Cards that are not allowed|listed below]]','scavenger_premiere_ds2':'Rare, Ultra Rare and Premium cards. [[Virtual cards]]',
 'legacy':"The [[Virtual Original|first Virtual Sets]] and [[Virtual Modern|today's Virtual Sets]]",'utinni':'Characters that are not Jawas, and more ([[#Tenets|the rules in full]])','open_no_virtual':'[[Virtual cards]]','open_no_virtual_m':'[[Virtual cards]]'}
def label(t):
    t=re.sub(r' \((?:PC|Decipher) [^()]*(?:card(?: \d)?|slip|\d{4}|post|sheet)\)$| \(Remastered(?: \d{4})?\)$','',t)
    return re.sub(r' \((?:Defensive Shield|Dark|Light|Reflections III|Virtual Shields|Virtual Block \d)\)$','',t)
C={}
def load_cards(ids):
    ids=[i for i in ids if i not in C]
    for n in range(0,len(ids),40):
        part=ids[n:n+40]; q=wk.call(action='query',titles='|'.join('Card:'+i for i in part),redirects=1,prop='revisions',rvprop='content',rvslots='main')['query']
        norm={x['from']:x['to'] for x in q.get('normalized',[])}; red={x['from']:x['to'] for x in q.get('redirects',[])}
        page={p['title']:(p['revisions'][0]['slots']['main']['content'] if p.get('revisions') else None) for p in q['pages']}
        for i in part:
            t=norm.get('Card:'+i,'Card:'+i); to=red.get(t,t); x=page.get(to) or ''
            im=re.search(r'\|\s*image\s*=\s*([^\n|]+)',x); sd=re.search(r'\|\s*side\s*=\s*([^\n|]+)',x)
            C[i]=[to,im.group(1).strip() if im else None,sd.group(1).strip() if sd else None]
            assert im and sd,(i,C[i])
    # an errata page may show only a strip of text: the card itself is the better picture
    for i,v in {'4_17':['Asteroid Sanctuary','Dagobah-L-asteroidsanctuary-decipher-card.png','Light'],'10_26':['Watch Your Step / This Place Can Be A Little Rough','Ref2-L-watchyourstep-decipher-card.png','Light']}.items(): C[i]=v
def gallery(ids):
    out=''
    for side in ('Dark','Light'):
        g=sorted([C[i] for i in ids if C[i][2]==side],key=lambda c:label(c[0]))
        if g: out+=f"\n'''{side} Side'''\n<gallery mode=\"nolines\" widths=\"165\" heights=\"230\">\n"+''.join(f"File:{im}|link={t}|[[{t}]]\n" if label(t)==t else f"File:{im}|link={t}|[[{t}|{label(t)}]]\n" for t,im,_ in g)+"</gallery>\n"
    return out
ROWS=[('Type','type'),('Card pool','cards'),('In use','played'),('Defined by','by'),('Designed by','by'),('Developed by','by'),('Also called','also'),('GEMP','gemp')]
WORDS='zero one two three four five six seven eight nine ten'.split()
REF=r'<ref[^>]*/>|<ref[^>]*>.*?</ref>'
def build(title,t):
    f=G[title]; c=f['code']; p={}
    old=re.search(r'\{\{Format at a glance\n(.*?)\n\}\}\n',t,re.S)
    if old:
        for k,v in re.findall(r'^\| *(\w+) *= *(.*?)(?=\n\| *\w+ *=|\Z)',old.group(1),re.S|re.M): p[k]=v.strip()
        place=t[:old.start()],t[old.end():]
    else:
        # an earlier "At a glance" part of these pages
        t=re.sub(r'== At a glance ==\n\{\|.*?\n\|\}\n\n?','',t,flags=re.S)
        for h in ('Banned cards','Also allowed','Cards that are not allowed'): t=t.replace(f'=== {h} ===',f'== {h} ==')
        lead_end=t.index('\n==')
        m=re.search(r"(?:^\* '''[^\n]*\n)+",t[:lead_end+1],re.M)
        rest=''
        if m:
            for line in m.group(0).rstrip('\n').split('\n'):
                b=re.match(r"\* '''(?:\[\[)?([^'\]]+?)(?:\]\])?:''' *(.*)$",line); k=dict(ROWS).get(b.group(1)) if b else None
                if k and k not in p: p[k]=b.group(2)
                else: rest+=line+'\n'
            place=t[:m.start()],rest+t[m.end():]
        else: place=t[:lead_end].rstrip('\n')+'\n\n',t[lead_end:]
        d=re.search(r'\n== Deck size ==\n(The default deck size on \[\[GEMP\]\] is 60 cards\.)((?:'+REF+r')*)\n(?=\n==)',place[1],re.S) or re.search(r'\n== Deck size ==\n(\{\| class="wikitable"\n! Default deck size on \[\[GEMP\]\]\n\| 60 cards\n\|\}\n[^\n]*)()\n(?=\n==)',place[1],re.S)
        if d: p['deck']='60 cards'+d.group(2); place=place[0],place[1][:d.start()]+place[1][d.end():]
    p['short']=f['description']
    if 'cards' not in p and cards(f): p['cards']=cards(f)
    elif cards(f) and not re.search(REF,p.get('cards','')) and f.get('family')=='Premiere - Decipher sets': p['cards']=cards(f)
    p.setdefault('deck',f"{f.get('deckSize') or 60} cards" if c!='anything_goes' else '10 to 60 cards')
    if c=='cube': p['deck']='40 cards on play.swccg.com, 45 on the Players Committee GEMP'
    if c in OUT: p['out']=OUT[c]
    n=len(f.get('banned',[])); body=place[1]
    if 0<n<=12:
        load_cards(f['banned']); p['banned']=f"{n} card{'s' if n>1 else ''}, [[#Banned cards|shown below]]"
        g=gallery(f['banned'])
        if '== Banned cards ==' in body: body=re.sub(r"(== Banned cards ==\n[^\n]*\n).*?(?=\n==)",lambda m:m.group(1)+g,body,count=1,flags=re.S)
        else:
            refs=[r for r in re.findall(r'<ref name="(gemp[^"]*)"',t)]; r=f'<ref name="{refs[0]}" />' if refs else ''
            i=body.index('\n== ') if '\n== ' in body else 0
            body=body[:i].rstrip('\n')+f"\n\n== Banned cards ==\nGEMP bans {'this card' if n==1 else 'these %s cards'%WORDS[n]}:{r}\n{g}"+body[i:]
            if not body.startswith('\n'): body='\n'+body
    elif c=='ewok': p['banned']='101 cards, [[#Ban list|listed below]]'
    elif c=='limited_resources': p['banned']='The strongest printed cards ([[#Card list|the list]])'
    if f.get('valid') and c=='classic_no_virtual_m': p['allowed']='14 cards from [[Reflections III]] with the Episode I icon, [[#Also allowed|shown below]]'
    if c=='premiere_set3': p['allowed']='12 [[Defensive Shield]]s of later sets, [[#Card pool|listed below]]'
    k=kind(f)
    if k: p['where']=f"{k} &rsaquo; {f['name']}"
    if 'gemp' not in p: p['gemp']=f"''{f['name']}'' (<code>{c}</code>)"
    order=['short','cards','allowed','out','banned','deck','type','played','by','also','where','gemp']
    call='{{Format at a glance\n'+''.join(f'| {k} = {p[k]}\n' for k in order if p.get(k))+'}}\n'
    # it stands first, above the article's own words: who looks a format up wants to know this
    text=(place[0].rstrip('\n')+'\n\n'+body.lstrip('\n')).lstrip('\n') if not old else place[0]+place[1].lstrip('\n')
    if old and body!=place[1]: text=place[0]+body.lstrip('\n')
    top=re.match(r'(?:(?:\{\{Hatnote[^\n]*\}\}|\[\[File:[^\n]*\]\])\n)*',text).end()
    new=text[:top]+call+text[top:]
    new=new.replace(' GEMP has no environment code for this pool.','')
    return re.sub(r'\n{3,}(?===|\{\{Format)','\n\n',new)
if __name__=='__main__':
    only=[a for a in sys.argv[1:] if not a.startswith('--')]; T=[x for x in G if not only or x in only]
    if '--save' in sys.argv:
        for t in T: print(t,*safe_save.save(wk.call,wk.token,t,lambda x,t=t:build(t,x),'The standard table: what the format is, what it allows and bans',review=wk.review)[:3],flush=True)
    else:
        os.makedirs('glance-new',exist_ok=True)
        for i in range(0,len(T),40):
            q=wk.call(action='query',prop='revisions',rvprop='ids|content',rvslots='main',titles='|'.join(T[i:i+40]))['query']
            for p in q['pages']:
                x=p['revisions'][0]['slots']['main']['content']; n=build(p['title'],x); assert build(p['title'],n)==n,p['title']
                lost=set(re.findall(r'<ref name="([^"]+)"',x))-set(re.findall(r'<ref name="([^"]+)"',n)); L=set(re.findall(r'\[\[([^\]|#]+)',x))-set(re.findall(r'\[\[([^\]|#]+)',n))
                print(p['title'],len(x),'->',len(n),'LOST REFS' if lost else '',lost or '','links gone' if L else '',L or '')
                open('glance-new/'+p['title'].replace('/','_')+'.wiki','w').write(n)
