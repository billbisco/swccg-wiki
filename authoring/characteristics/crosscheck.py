'''Cross-check a characteristic table against swccg-gemp keywords and the PC card JSON (swccg-guild/work#1571).
  python3 crosscheck.py smuggler   -> lists cards one source has and the wiki table does not (and the reverse).'''
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import *
word = sys.argv[1]; k = cfg(word)
rs, review = rows(word)
inv = {}
for fk, l in FAM.items():
    for c in l:
        for g in gids(c): inv.setdefault(g, (fk, c['page'], c.get('set')))
yes = {}   # gempId -> in table?
for r in rs:
    for fk in [r['fam']]:
        for c in FAM[fk]:
            for g in gids(c): yes[g] = c.get('set') in r['sets']
probs = []
for g, v in sorted(G.items()):
    if k['kw'] & set(v['kw'] + v.get('mod', [])):
        fam = inv.get(g)
        if not fam: probs.append(('GEMP only (no wiki page with this gemp id)', g, v['title'], v['type']))
        elif not yes.get(g): probs.append(('GEMP yes, wiki table no', g, v['title'], fam[1], fam[2], 'conditional/granted' if k['kw'] & set(v.get('mod', [])) else ''))
for g, (t, ch) in sorted(PJ.items(), key=lambda x: str(x[0])):
    if word.lower() in ch:
        fam = inv.get(g)
        if not fam: probs.append(('PC JSON only (no wiki page with this gemp id)', g, t))
        elif not yes.get(g): probs.append(('PC JSON yes, wiki table no', g, t, fam[1], fam[2]))
for g, y in sorted(yes.items()):
    if not y: continue
    ge = g in G and bool(k['kw'] & set(G[g]['kw'] + G[g].get('mod', [])))
    pj = g in PJ and word.lower() in PJ[g][1]
    if g in G and not ge: probs.append(('wiki table yes, GEMP no', g, G[g]['title'], inv[g][1]))
    if g in PJ and not pj: probs.append(('wiki table yes, PC JSON no', g, PJ[g][0], inv[g][1]))
for p in probs: print(*p, sep=' | ')
print('rows', len(rs), '| problems', len(probs), '| mention-only families', len(review))
