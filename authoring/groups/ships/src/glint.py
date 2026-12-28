'''Checks on the starship, vehicle and creature group output.   python3 glint.py <outdir> [--live]   (exit 1 on a problem)
1 groups.json equals what card data gives now; 2 every anchor exists; 3 every quoted card phrase in the prose is on that card;
4 at most four values; 5 GEMP and Players Committee differences are the recorded ones; 6 (--live) every linked page exists or is one of ours.'''
import sys, glob
from gpages import *
import cross
od = sys.argv[1]; bad = []
def link(k): g = GR[k]; return g.page + ('#' + g.section if g.section else '')
J = json.load(open(od + '/groups.json')); now = {p: [[l, link(l)] for l in v] for p, v in values(M).items()}
if J != now: bad += [('groups.json out of date', p) for p in set(J) ^ set(now) or [p for p in J if J[p] != now[p]]]
bad += [('more than four', p, v) for p, v in J.items() if len(v) > 4]
F = {os.path.basename(f)[:-5]: open(f).read() for d in ('pages', 'existing') for f in glob.glob(f'{od}/{d}/*.wiki')}
idx = json.load(open(od + '/index.json')); tg = {t for v in J.values() for _, t in v} | {v['page'] for v in idx.values()}
for t in sorted(tg):
    p, _, a = t.partition('#')
    if p not in F: bad.append(('no page', t))
    elif a and f'\n== {a} ==\n' not in F[p]: bad.append(('no anchor', t))
flat = lambda s: re.sub(r'[“”‘’"\']', "'", s).lower()
nq = 0
for t in P_:
    prose = [x for x in F[t].split('\n') if x and not x.startswith(('|', '{|', '!', '<!--'))]
    for ln in prose:
        x = re.sub(r'<ref[^>]*/>|<ref[^>]*>.*?</ref>', '', ln)
        cards = [c.split('|')[0] for c in re.findall(r'\[\[([^\]]*)\]\]', x)]; txt = ' '.join(flat(re.sub(r'\b[\w#<>= ]*\|', '', text(PG[c], 'game_text') + ' ' + text(PG[c], 'game_text'))) + flat(text(PG[c], 'game_text')) + flat(cls(PG[c])) for c in cards if c in PG)
        for qv in re.findall(r'“([^”]{12,})”', x):
            nq += 1
            if flat(qv) not in txt and qv not in ('Has ship-docking capability', 'Parasite: None.'): bad.append(('quote not on a linked card', t, qv))
KNOWN = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'known_diffs.json'))) if True else {}
for s, k, d, i, l in cross.run()[0]:
    if s == 'GEMP' and f'{k}|{d}|{i}' not in KNOWN: bad.append(('new GEMP difference', k, d, i, l[:3]))
    if s == 'PC' and d == 'pc+': bad.append(('Players Committee label we do not have', k, i, l[:3]))
if '--live' in sys.argv:
    from api import q
    L = sorted({a.split('|')[0].split('#')[0] for x in F.values() for a in re.findall(r'\[\[([^\]]*)\]\]', x)} | set(J)); L = [a for a in L if a and not a.startswith(('Category:', 'Media:', 'File:', ':', 'http'))]
    for i in range(0, len(L), 50):
        r = q(action='query', titles='|'.join(L[i:i + 50]))['query']
        for p in r['pages']:
            if p.get('missing') and p['title'] not in F and p['title'] != 'Card groups': bad.append(('red link', p['title']))
    print('links checked', len(L))
for b in bad: print(*b)
print('pages', len(F), 'infobox pages', len(J), 'quotes', nq, 'problems', len(bad)); sys.exit(1 if bad else 0)
