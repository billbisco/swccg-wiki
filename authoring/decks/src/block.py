"""Stage 5: card-page "Decks" block. Writes block/ : bucket_<X>.wiki (one row per card article), deck_<n>.wiki (one line per notable deck),
the two display templates, and sizes. Text is ready for Template:Card decks..."""
import json,re,collections,os,sys
from cards import D,PG,FM,SM,CARD,FAMP,isv
from build_const import SIDEEV,level
B=(__import__('os').environ['DECKS_DIR'] + '/block/')
NB=50                                  # deck lines are spread over NB pages by id modulo NB
def tier(d):
    """1 world finalist, 2 world top 8, 3 continental/national top 8 , 4 winner of any other event, 5 other world, 6 other top 8, 7 rest"""
    et,r=d['event_type'],d['rank_max'] or 999
    if d['stage'] and SIDEEV.search(d['stage']):return 7
    if et=='world':return 1 if r<=2 else 2 if r<=8 else 5
    if et in('continental','national') and r<=8:return 3
    if d['event'] and r==1:return 4
    return 6 if d['event'] and r<=8 else 7
def key(d):return (tier(d),d['rank_max'] or 999,not d['event'],-(d['year'] or 0),[-ord(c) for c in (d['date'] or '')],d['id'])
def notable(L,n=5):
    if len(L)<=n:return sorted((D[i] for i in L),key=key)      # few enough to show every deck
    out=[];who=set()
    for d in sorted((D[i] for i in L),key=key):
        w=tuple(sorted(p['page'] or p['name'] for p in d['players'])) or (d['page'],)
        if any(x in who for x in w):continue
        who|=set(w);out.append(d)
        if len(out)==n:break
    return out
def esc(s):return s.replace('|','{{!}}').replace('[','&#91;').replace(']','&#93;')
def ordn(n):return str(n)+('th' if 10<=n%100<=20 else {1:'st',2:'nd',3:'rd'}.get(n%10,'th'))
SITE={'decktech.net':'DeckTech','gameplayersnetwork.com':'Game Players Network','trandosite.mcmail.com':'Trandosite','decipher.com':'Decipher'}
def line(d):
    who=' and '.join('[[%s|%s]]'%(p['page'],esc(p['name'])) if p['page'] and p['page']!=p['name'] else '[[%s]]'%p['name'] if p['page'] else esc(p['name']) for p in d['players'][:2])
    nm=d['strategy'] or d['title'] or (d['side']+' Side deck' if d['side'] else d['page'])
    s="[[%s|%s]]"%(d['page'],esc(nm))+(', '+who if who else '')
    if d['event']:
        e=d['event'];st=d['stage'] if d['stage']!='Published lists' else None
        ev='[[%s]]'%e['page'] if e['page'] else esc(e['name'])
        if d['rank']:s+=', %s at %s'%(ordn(d['rank']),ev)
        elif d['rank_max'] and d['finish'] and not re.search(r'top',d['finish'],re.I):s+=', %s at %s'%(re.sub(r'^(\d+)(?:st|nd|rd|th)?[–-](\d+)(?:st|nd|rd|th)?$',lambda m:ordn(int(m[1]))+' to '+ordn(int(m[2])),esc(d['finish'])),ev)
        elif d['rank_max']:s+=', top %d at %s'%(d['rank_max'],ev)
        else:s+=', '+ev
        if st and not d['rank_max']:s+=' (%s)'%esc(st)
        if not re.search(r'\b(19|20)\d\d\b',e['name']) and d['year']:s+=', %d'%d['year']
    elif d['year']:s+=', posted%s in %d'%(' on '+SITE[d['source']] if d['source'] in SITE else '',d['year'])
    return s
def years(L):
    y=[D[i]['year'] for i in L];return min(y),max(y)
ROWS={};USED={}
for p,s in PG.items():
    f=CARD[p]['fam'];N=notable(s['decks'])
    a,b=years(s['decks'])
    ROWS[p]=dict(n=len(s['decks']),all=len(FM[f]['decks']),y1=a,y2=b,decks=[d['id'] for d in N])
    for d in N:USED[d['id']]=d
def fm(n):return '{:,}'.format(n)
def rowtext(r):
    v=[str(r['n']),str(r['all']) if r['all']!=r['n'] else '',str(r['y1']),str(r['y2']) if r['y2']!=r['y1'] else '']+[str(x) for x in r['decks']]
    return '{{Card decks|page={{{page}}}|'+'|'.join(v)+'}}'
def bucket(p):
    c=p[0].upper();return c if 'A'<=c<='Z' else '0' if c.isdigit() else None
# --- display template. PLACEHOLDER address of the GEMP deck browser: change it here, in one place.
BROWSER='https://play.swccg.com/decks/?card={{urlencode:{{{page}}}}}'
DISPLAY='''<includeonly>{{#if:{{{1|}}}|<nowiki />
<h2>Decks</h2>
{{#ifeq:{{{1}}}|1|This card is in '''+"""'''1'''"""+''' [[Decklists|decklist]] on this wiki, from {{{3}}}|This card is in '''+"""'''{{formatnum:{{{1}}}}}'''"""+''' [[Decklists|decklists]] on this wiki, {{#if:{{{4|}}}|from {{{3}}} to {{{4}}}|all from {{{3}}}}}}}{{#if:{{{2|}}}|&#32;({{formatnum:{{{2}}}}} counting its other versions)}}.{{#ifexpr:{{{1}}}>5|&#32;Among them:}}
{{#if:{{{5|}}}|* {{Card decks/deck|{{{5}}}}}}}{{#if:{{{6|}}}|
* {{Card decks/deck|{{{6}}}}}}}{{#if:{{{7|}}}|
* {{Card decks/deck|{{{7}}}}}}}{{#if:{{{8|}}}|
* {{Card decks/deck|{{{8}}}}}}}{{#if:{{{9|}}}|
* {{Card decks/deck|{{{9}}}}}}}{{#ifexpr:{{{1}}}>5|<nowiki />

[BROWSER All {{formatnum:{{{1}}}}} decks]}}
}}</includeonly>'''.replace('BROWSER',BROWSER)
if __name__=='__main__':
    os.makedirs(B,exist_ok=True)
    for f in os.listdir(B):os.remove(B+f)
    G=collections.defaultdict(dict);odd=[]
    for p,r in ROWS.items():
        b=bucket(p)
        (G[b].__setitem__(p,rowtext(r)) if b else odd.append(p))
    tot=0;mx=0
    for b,d in G.items():
        t='<includeonly>{{#switch:{{{page|}}}\n'+'\n'.join('|'+p.replace('=','{{=}}')+'='+x for p,x in sorted(d.items()))+'\n|#default=\n}}</includeonly>'
        open(B+'bucket_%s.wiki'%b,'w').write(t);tot+=len(t.encode());mx=max(mx,len(t.encode()))
    q=collections.defaultdict(list);dt=0;dm=0
    for i,d in sorted(USED.items()):q[i%NB].append('|%d=%s'%(i,line(d)))
    for n,l in q.items():
        t='<includeonly>{{#switch:{{{1|}}}\n'+'\n'.join(l)+'\n|#default=\n}}</includeonly>';open(B+'deck_%d.wiki'%n,'w').write(t);dt+=len(t.encode());dm=max(dm,len(t.encode()))
    open(B+'Card_decks.wiki','w').write(DISPLAY)
    open(B+'Card_decks_deck.wiki','w').write('<includeonly>{{Card decks/deck/{{#expr:{{{1}}} mod %d}}|{{{1}}}}}</includeonly>'%NB)
    L=sorted(G,key=lambda x:(x=='0',x));al=[x for x in L if x!='0']
    open(B+'Card_decks_data.wiki','w').write('<includeonly>{{#switch:{{padleft:|1|{{{page|}}}}}|'+'|'.join(al)+'={{Card decks/data/{{padleft:|1|{{{page|}}}}}|page={{{page|}}}}}'+('|'+'|'.join('0123456789')+'={{Card decks/data/0|page={{{page|}}}}}' if '0' in G else '')+'|#default=}}</includeonly>')
    open(B+'PATCH_Template_Card.txt','w').write('In Template:Card, straight after the Rulings block and before {{#if:{{{pulled_by|}}}|... insert:\n\n{{#ifeq:{{{decks|}}}|none||{{Card decks/data|page={{FULLPAGENAME}}}}}}\n\nFile names here -> wiki: Card_decks = Template:Card decks; Card_decks_deck = Template:Card decks/deck; deck_N = Template:Card decks/deck/N; Card_decks_data = Template:Card decks/data; bucket_X = Template:Card decks/data/X\n')
    print('rows',len(ROWS),'buckets',len(G),'bytes',tot,'largest',mx,'odd',odd,'| notable decks',len(USED),'pages',len(q),'bytes',dt,'largest',dm)
    inline=sum(sum(len(line(D_).encode())+2 for D_ in map(USED.get,r['decks'])) for r in ROWS.values());print('if lines were stored in the rows:',tot+inline)
    print(collections.Counter(tier(d) for d in USED.values()))
    import random;random.seed(1)
    for p in ['Heading For The Medical Frigate','Darth Vader, Dark Lord Of The Sith']+random.sample([p for p in ROWS if 80<ROWS[p]['n']<120],4)+random.sample([p for p in ROWS if ROWS[p]['n']==1],4)+random.sample([p for p in ROWS if isv(p) and ROWS[p]['n']>200],3):
        print('##',p,ROWS[p]);[print('   ',line(USED[i])) for i in ROWS[p]['decks']]
