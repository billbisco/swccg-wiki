from sgroups import *
X = json.load(open(os.path.join(DATA, 'card_blueprint_database.json'))); GI = {}
for x in X:
    if x['cardId'].endswith('_BACK'): continue
    p = x['cardId'].split('_'); GI[p[0] + '_' + p[1].lstrip('0')] = x
PC = {}
for f in ('Light', 'Dark'):
    for x in json.load(open(os.path.join(DATA, f + '.json')))['cards']:
        p = str(x.get('gempId')).split('_')
        if len(p) > 1: PC[p[0] + '_' + p[1].lstrip('0')] = x['front']
M_ = lambda *a: (lambda x: bool(set(a) & set(x.get('modelTypes') or [])))
K_ = lambda *a: (lambda x: bool(set(a) & set(x.get('keywords') or [])))
I_ = lambda *a: (lambda x: bool(set(a) & {i['icon'] for i in x.get('icons') or []}))
OR = lambda *f: (lambda x: any(g(x) for g in f))
ALLI = ('INDEPENDENT', 'REPUBLIC', 'TRADE_FEDERATION', 'SEPARATIST', 'CLONE_ARMY', 'FIRST_ORDER', 'RESISTANCE')
GT = {'Rebel starship': lambda x: x['side'] == 'LIGHT' and not I_(*ALLI)(x), 'Imperial starship': lambda x: x['side'] == 'DARK' and not I_(*ALLI)(x)}
for n in ICON: GT[n] = I_(n.upper().replace(' ', '_'))
for n in SQ: GT[n + ' Squadron'] = K_(n.upper() + '_SQUADRON')
src = open(os.environ.get('GEMP', 'swccg-gemp') + '/src/gemp-swccg-logic/src/main/java/com/gempukku/swccgo/filters/Filters.java').read()
def flt(n): 
    m = re.search(r'Filter ' + n + r' = (.*?);\n', src, re.S)
    return OR(M_(*re.findall(r'ModelType\.(\w+)', m.group(1))), K_(*re.findall(r'Keyword\.(\w+)', m.group(1))))
for n in ('bomber', 'freighter', 'cruiser', 'corvette', 'transport', 'speeder', 'swoop', 'skiff', 'sandcrawler', 'bantha', 'cloud_car', 'snub_fighter'): GT[n.replace('_', ' ')] = flt(n)
GT['dreadnaught'] = flt('Dreadnaught')
GT['Star Destroyer'] = lambda x: any('STAR_DESTROYER' in m for m in x.get('modelTypes') or [])
GT['TIE'] = lambda x: any(m.startswith('TIE') for m in x.get('modelTypes') or [])
GT.update({'Medium Transport': K_('MEDIUM_TRANSPORT'), 'enclosed': K_('ENCLOSED'), 'dewback': K_('DEWBACK'), 'selective': I_('SELECTIVE_CREATURE'), 'parasite': K_('PARASITE'), 'wampa': K_('WAMPA'),
           'ship-docking capability': lambda x: x.get('cardSubtype') == 'CAPITAL' or K_('SHIP_DOCKING_CAPABILITY')(x)})
PCN = {'Rebel starship': 'rebel (starship)', 'Imperial starship': 'imperial (starship)', 'Independent': 'independent (starship)', 'Republic': 'republic (starship)', 'Trade Federation': 'trade federation (starship)', 'Resistance': 'resistance (starship)', 'First Order': 'first order (starship)',
       'ship-docking capability': 'ship-docking capability', 'enclosed': 'enclosed', 'bomber': 'bomber', 'selective': 'selective', 'parasite': 'parasite', 'speeder': 'speeder', 'freighter': 'freighter', 'swoop': 'swoop', 'sandcrawler': 'sandcrawler', 'skiff': 'skiff', 'bantha': 'bantha', 'wampa': 'wampa'}
def run():
    MM, SRC = build(); out = []
    byg = collections.defaultdict(list)
    for c in SV:
        for i in gids(c): byg[i].append(c)
    ng = np = 0
    for k, g in GR.items():
        for i, cl in sorted(byg.items()):
            cl = [c for c in cl if c['type'] in g.types]
            if not cl: continue
            w = {c['page']: c['page'] in MM[k].get(famkey(c), {}) for c in cl}
            if i in GI and GI[i].get('cardCategory') in ('STARSHIP', 'VEHICLE', 'CREATURE') and k in GT:
                ng += 1; a = GT[k](GI[i])
                bad = [p for p, v in w.items() if v != a]
                if bad: out.append(('GEMP', k, 'wiki+' if not a else 'gemp+', i, bad))
            if i in PC and k in PCN:
                np += 1; a = PCN[k] in {q.lower() for q in PC[i].get('characteristics') or []}
                bad = [p for p, v in w.items() if v != a]
                if bad: out.append(('PC', k, 'wiki+' if not a else 'pc+', i, bad))
    return out, ng, np, byg
if __name__ == '__main__':
    out, ng, np, byg = run()
    print('ids', len(byg), 'gemp comparisons', ng, 'pc', np)
    c = collections.Counter((a, k, s) for a, k, s, i, b in out)
    for k, v in c.items(): print(k, v)
    print(); 
    for r in out:
        if r[0] == 'GEMP': print(*r[1:4], r[4][:6], len(r[4]))
