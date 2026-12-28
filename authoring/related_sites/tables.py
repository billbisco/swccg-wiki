import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from common import *
SETPAGE=json.load(open(os.path.join(DATA,'setpage.json')))
PMEM=json.load(open(os.path.join(DATA,'persona_members.json')))
DORDER=['Premiere Limited','Premiere Unlimited','Premiere Two-Player Introductory Game','A New Hope','Hoth','The Empire Strikes Back Introductory Two-Player Game','Dagobah','Cloud City',"Jabba's Palace",'Special Edition','Endor','Official Tournament Sealed Deck',"Jabba's Palace Sealed Deck",'Death Star II','Death Star II Light Side Starter Deck','Death Star II Dark Side Starter Deck','Reflections','Tatooine','Coruscant','Reflections II: Expanding the Galaxy','Theed Palace','Reflections III']
REPRINT=re.compile(r'Revised|Japanese|Unlimited|Two-Player|Introductory|Reflections|Starter Deck|Remastered')
AR="[https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf Advanced Rulebook] (2023)"
def setrank(s):
    s=s or ''
    if s in DORDER: return (0,DORDER.index(s))
    m=re.match(r'Virtual (Set|Block) (\d+)',s)
    if m: return (1,int(m.group(2)))
    return (2,0)
_MON={m:i for i,m in enumerate(['january','february','march','april','may','june','july','august','september','october','november','december'],1)}
def _date(s):
    s=re.sub(r'<ref.*','',s or '',flags=re.S)
    m=re.search(r'(\d{1,2}) (\w+) (\d{4})',s)
    if m and m.group(2).lower() in _MON: return (int(m.group(3)),_MON[m.group(2).lower()],int(m.group(1)))
    m=re.search(r'(\w+) (\d{1,2}),? (\d{4})',s)
    if m and m.group(1).lower() in _MON: return (int(m.group(3)),_MON[m.group(1).lower()],int(m.group(2)))
    m=re.search(r'(\w+) (\d{4})',s)
    if m and m.group(1).lower() in _MON: return (int(m.group(2)),_MON[m.group(1).lower()],1)
    return None
SETDATE={}
for _c in C:
    _d=_date(_c.get('released'))
    if _d and _c.get('set') and (_c['set'] not in SETDATE or _d<SETDATE[_c['set']]): SETDATE[_c['set']]=_d
for _n in range(1,6): SETDATE['Virtual Block %d'%_n]=(2009,9,_n)  # no date on the set pages; keep block order
_sf=os.path.join(DATA,'setdate.json')
if os.path.exists(_sf):  # set page Released/Date rows win over card data
    for _s,_d in json.load(open(_sf)).items():
        if _d: SETDATE[_s]=tuple(_d)
def setdate(s):
    """Release order of a set: its set page date (setdate.json), else the earliest card release date in card data."""
    return SETDATE.get(s or '',(9999,0,0)), s or ''
def is_site(c):
    return c.get('type')=='Location' and ':' in norm(c.get('title')) and (c.get('subtype') or '')!='System'
SITES=[c for c in C if is_site(c)]
SBY=collections.defaultdict(list)
for c in SITES: SBY[site_prefix(c)[0]].append(c)
def xpages(x):
    xc=[c for c in C if c.get('type') in ('Location','Starship','Vehicle') and x in xnames(c) and not is_site(c)]
    seen={c['page'] for c in xc}
    for m in PMEM.get(x,[]):
        if m in P and not is_site(P[m]) and m not in seen: xc.append(P[m]); seen.add(m)
    return xc
def kind(x,xc):
    t=collections.Counter(c.get('type') for c in xc).most_common(1)[0][0]
    if t=='Starship': return 'starship'
    if t=='Vehicle': return 'vehicle'
    if any((c.get('subtype') or '')=='Sector' for c in xc): return 'sector'
    return 'system'
def head_target(x,side,xc):
    fs=families([c for c in xc if x in xnames(c)] or xc)
    def k(f):
        h=f[1][0]
        return (h.get('side')!=side, bool(re.search(r'Revised',h['page']+(h.get('set') or ''))), setrank(h.get('set')), len(h['page']))
    return sorted(fs,key=k)[0][1][0]['page']
def site_rows(x):
    rows=[]
    for k,l in families(SBY[x]):
        h=l[0]; sets=[]
        for c in l:
            s=c.get('set')
            if not s or s in sets: continue
            if c is not h and REPRINT.search(s): continue
            sets.append(s)
        sets.sort(key=lambda s:(s!=h.get('set'),setdate(s)))
        rows.append(dict(head=h['page'],title=norm(h['title']),side=h.get('side'),sets=sets,pages=[c['page'] for c in l]))
    rows.sort(key=lambda r:(setdate(r['sets'][0] if r['sets'] else ''),r['title'].lower(),r['side']!='Light'))
    return rows
def italic(x,kd): return f"''{x}''" if kd in('starship','vehicle') else x
def table(x):
    xc=xpages(x); kd=kind(x,xc); rows=site_rows(x)
    al=[a for a,b in ALIAS.items() if b==x and a!='Yavin IV' and any(site_prefix(c)[1]==a for c in SBY[x])]
    X=italic(x,kd)
    if kd in('starship','vehicle'):
        intro=f"These sites are related to the {kd} {X}: a card at one of them is aboard {X}."
        cite="Chapter 4, Prepositions (''aboard'': \"at any site related to that starship or vehicle\")"
    elif kd=='sector':
        intro=f"These sites are related only to the {x} (an asteroid sector)."
        cite="Chapter 9, Related Locations (\"The Big One Cave is related only to the Big One\")"
    else:
        intro=f"These sites{' and sectors' if any((P[r['head']].get('subtype') or '')=='Sector' for r in rows) else ''} are related to the {x} system: they deploy on {x}, Light Side and Dark Side, from every set."
        if al: intro+=' '+' '.join(f"{a} sites are {x} sites, although their titles do not say so." for a in al)
        cite="Chapter 9, Related Locations (sites deployed to the same system are \"related to that system\")"
    out=['{{#ifeq:{{{heading|}}}|no||<h2>Related sites</h2>}}',
         f'<div class="card-related-sites">{intro} <small>({AR}, {cite}.)</small> Sites are listed by the release date of their first set, then alphabetically. Each site links to its first published version; the Set(s) column links each set it was printed in.',
         '{| class="wikitable card-sites"','! Site !! Side !! Set(s)']
    for r in rows:
        sl=' · '.join(f"[[{SETPAGE.get(s,s)}|{s}]]" if SETPAGE.get(s,s)!=s else f"[[{s}]]" for s in r['sets'])
        lab=r['title'] if r['head']==r['title'] else f"{r['head']}|{r['title']}"
        out+=['|-',f"| [[{lab}]] || [[{r['side']} Side|{r['side']}]] || {sl}"]
    out.append('|}</div>')
    return '\n'.join(out)+'<noinclude>\n'+f"Related sites table for {X} ([[Template:Related sites]]; swccg-guild/work#1536). Generated from card data: every card whose title is ''{x}: …''{''.join(f' or {a}: …' for a in al)}, one line per site family. Do not edit by hand; regenerate or add the new site's family in the same pattern.\n[[Category:Related sites templates]]</noinclude>", rows, xc, kd
if __name__=='__main__':
    t,r,xc,kd=table(sys.argv[1]); print(t); print(len(r),kd,[c['page'] for c in xc])
    for side in ('Light','Dark'): print(side, head_target(sys.argv[1],side,xc))
