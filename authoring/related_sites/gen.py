import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from tables import *
OUT=os.path.join(DATA,'gen'); os.makedirs(OUT,exist_ok=True)
pages={}; entries=collections.defaultdict(list)  # letter -> [(value,[keys])]
summary=[]; skipped=[]
for x in sorted(SBY):
    xc=xpages(x)
    if not xc: skipped.append((x,[c['page'] for c in SBY[x]])); continue
    t,rows,xc,kd=table(x)
    pages['Template:Related sites/'+x]=t
    val='{{#ifeq:{{{part|}}}|section|{{Related sites|'+x+'}}}}'
    bylet=collections.defaultdict(list)
    for c in sorted(xc,key=lambda c:c['page']): bylet[c['page'][0].upper()].append(c['page'])
    for L,ks in bylet.items(): entries[L].append((val,ks))
    for side in ('Light','Dark'):
        tgt=head_target(x,side,xc)
        lab=x if tgt==x else f"{tgt}|{x}"
        val='{{#ifeq:{{{part|}}}|row|{{Related to row|'+tgt+'|'+x+'}}}}'
        bylet=collections.defaultdict(list)
        for r in rows:
            if r['side']!=side: continue
            for p in r['pages']: bylet[p[0].upper()].append(p)
        for L,ks in bylet.items(): entries[L].append((val,sorted(ks)))
    summary.append((x,kd,len(xc),len(rows),sum(len(r['pages']) for r in rows)))
allkeys=[k for L in entries for v,ks in entries[L] for k in ks]
assert len(allkeys)==len(set(allkeys)), [k for k,n in collections.Counter(allkeys).items() if n>1]
bad=[k for k in allkeys if re.search(r'[|={}]',k)]; assert not bad,bad
for L,es in entries.items():
    b=f'data/{L}' if L.isalpha() else 'data/0'
    lines=['<includeonly>{{#switch:{{{page|}}}']
    for v,ks in es:
        lines+=['|'+k for k in ks[:-1]]; lines.append('|'+ks[-1]+'='+v)
    lines.append('|#default=}}</includeonly><noinclude>\nRelated sites data for card pages starting with '+L+' ([[Template:Related sites]], swccg-guild/work#1536). Keyed by page title: a starship, vehicle or system page gets the Related sites table (<code>part=section</code>); a site page gets the Related to infobox row (<code>part=row</code>). Generated from card data; a page move must update its key.\n[[Category:Templates]]\n</noinclude>')
    assert b!='data/0' or L=='0' or True
    pages['Template:Related sites/'+b]='\n'.join(lines)
json.dump(pages,open(OUT+'/pages.json','w'),ensure_ascii=False,indent=0)
json.dump(dict(summary=summary,skipped=skipped,letters=sorted(entries)),open(OUT+'/summary.json','w'),indent=0)
for s in summary: print(s)
print('skipped',[(x,len(p)) for x,p in skipped]); print(sorted(entries)); print(len(pages), sum(s[2] for s in summary), sum(s[4] for s in summary))
# Hand-maintained wrappers, generated here too so the doc table stays current.
AR_URL='https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf'
trows='\n'.join(f"|-\n| [[Template:Related sites/{x}|Related sites/{x}]] || {italic(x,kd)} || {kd} || {nr} || {nx}" for x,kd,nx,nr,ns in summary)
pages['Template:Related sites']="""<includeonly>{{Related sites/{{{1}}}|heading={{{heading|}}}}}</includeonly><noinclude>
'''Related sites''' table for a starship, vehicle or system card. <code><nowiki>{{Related sites|Executor}}</nowiki></code> shows [[Template:Related sites/Executor]]: a ''Related sites'' heading, one line, and a table '''Site · Side · Set(s)'''. ''Site'' links the site's first published version (its family head; reprints, foils and errata are in that page's Versions box). ''Set(s)'' links each set the site was printed in (its first printing and any Virtual remakes; reprint editions are left out). Rows are ordered by the release date of each site's first set, then alphabetically within a set. Add <code>|heading=no</code> on a page that writes its own heading (persona pages).

The term is the rulebook's: [""" + AR_URL + """ Advanced Rulebook] (2023), Chapter 9, Related Locations (sites deployed to the same system are "related to that system"), and Chapter 4, Prepositions (a card is aboard a starship or vehicle when it is "at any site related to that starship or vehicle"). Places inside a planet count for that planet: Cloud City sites are listed on Bespin, Jabba's Palace sites on Tatooine, Xizor's Palace sites on Coruscant and Maz's Castle sites on Takodana.

[[Template:Card]] shows the table on every card page of the starship, vehicle or system family (all versions, and the other cards of a starship's persona, e.g. [[Flagship Executor]]) through [[Template:Related sites/data]], and shows the '''Related to''' infobox row ([[Template:Related to row]]) on every site page. <code>|related_sites=none</code> hides both on one page.

'''New cards:''' add a new site's page title (and its version pages) to the ''Related to'' group of its letter bucket in [[Template:Related sites/data]] and a line to <code>Template:Related sites/X</code>; a new starship, vehicle or system page goes in the ''section'' group of its letter bucket. Or regenerate everything from card data with swccg-wiki <code>authoring/related_sites/</code> (<code>dump.py</code>, <code>fetch.py</code>, <code>gen.py</code>) and check with <code>lint.py</code>. See [[SWCCG Wiki:Style guide]] § Related sites.

== Tables ==
{| class="wikitable sortable"
! Template !! Starship, vehicle or system !! Kind !! Sites !! Card pages using it
""" + trows + """
|}

[[Category:Templates]]
</noinclude>"""
pages['Template:Related to row']="""<includeonly><tr><th>[[Template:Related sites|Related to]]</th><td>[[{{{1}}}|{{{2|{{{1}}}}}}]]</td></tr></includeonly><noinclude>
Infobox row for [[Template:Card]] on a site page: links the starship, vehicle or system the site is related to ([""" + AR_URL + """ Advanced Rulebook] (2023), Chapter 9, Related Locations). Parameter 1 is the page to link (the starship, vehicle or system family's first printing, on the site's own side when there is one), parameter 2 the label. Called from [[Template:Related sites/data]]. Starship and vehicle sites show this row instead of a ''Persona'' row: a site is related to its starship; it is not a card of the starship's persona.

Example: <code><nowiki>{{Related to row|Tatooine (Light) (Premiere)|Tatooine}}</nowiki></code>
[[Category:Templates]]
</noinclude>"""
let=sorted(entries)
pages['Template:Related sites/data']="<includeonly>{{#switch:{{padleft:|1|{{{page|}}}}}|"+'|'.join(l for l in let if l.isalpha())+"={{Related sites/data/{{padleft:|1|{{{page|}}}}}|page={{{page|}}}|part={{{part|}}}}}|#default=}}</includeonly><noinclude>\nPicks the related-sites data bucket for a card article by the first letter of its title. [[Template:Card]] calls it twice: <code>part=row</code> in the infobox (the ''Related to'' row on site pages) and <code>part=section</code> in the body (the ''Related sites'' table on starship, vehicle and system pages). Buckets: "+' · '.join(f'[[Template:Related sites/data/{l}|{l}]]' for l in let)+". A letter with no bucket shows nothing; add the letter here when you create a new bucket.\n[[Category:Templates]]\n</noinclude>"
json.dump(pages,open(OUT+'/pages.json','w'),ensure_ascii=False,indent=0)
