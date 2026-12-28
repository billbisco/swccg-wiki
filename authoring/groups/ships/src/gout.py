'''Outputs for the shared merge: groups.json (infobox), index.json and hub_sections.wiki (hub), extended existing articles.
  python3 gout.py <outdir> [--live]     --live also fetches the nine existing articles and inserts the new sections'''
import sys
import gpages as Z
from gpages import *
od = sys.argv[1]
def link(k): g = GR[k]; return g.page + ('#' + g.section if g.section else '')
O = values(M)
J = {p: [[l, link(l)] for l in v] for p, v in sorted(O.items())}
assert max(map(len, J.values())) <= 8
json.dump(J, open(od + '/groups.json', 'w'), indent=0, ensure_ascii=False)
HUB = {}
ar, gl, gs = '<ref name="ar2023" />', '<ref name="gl20" />', '<ref name="glsupp" />'
word = lambda w: f'“{w}” in the class or title{ar}'
def h(k, rule, typ='Starship', label=None, tgt=None): HUB[k] = (typ, label or k, tgt or link(k), rule)
h('Rebel starship', 'Light Side, with no other allegiance icon' + ar + gl); h('Imperial starship', 'Dark Side, with no other allegiance icon' + ar + gl)
for n in ICON: h(n, 'the icon' + ar + (gl if n == 'Independent' else ''), label=n + (' starship' if n not in ('Separatist', 'Clone Army', 'First Order') else ' starship or vehicle'), tgt=GR[n].page)
for n in SQ: h(n + ' Squadron', 'title, lore or game text' + ar + gs)
h('bomber', 'class B-wing or TIE/sa' + ar + gs); h('snub fighter', 'class A-wing, B-wing, X-wing, Y-wing or Z-95' + ar); h('ship-docking capability', 'all capital starships, and others whose game text says so' + ar)
for n in ('freighter', 'transport', 'Medium Transport', 'cruiser', 'corvette', 'dreadnaught', 'Star Destroyer', 'TIE'): h(n, word(n) + (', and two rulings' if n in ('transport', 'Medium Transport') else ''))
h('enclosed', '“enclosed” in lore' + ar + gs, 'Vehicle')
for n in VG: h(n, word(n), 'Vehicle')
h('selective', 'the Selective Creature icon' + ar + gs, 'Creature', tgt='Selective Creature'); h('parasite', '“Parasite:” in game text, and three named in the rulebook' + ar, 'Creature'); h('wampa', '“wampa” in title, and One-Arm by a ruling' + ar, 'Creature')
IDX = {}; sec = {'Starship': [], 'Vehicle': [], 'Creature': []}
for k, (typ, lab, tgt, rule) in HUB.items():
    rs = rows(k); l = sum(r['side'] == 'Light' for r in rs)
    IDX[lab] = dict(page=tgt, type=typ, cards=len(rs), light=l, dark=len(rs) - l); sec[typ].append(f'| [[{tgt}|{lab}]] || {len(rs)} || {l} || {len(rs) - l} || {rule}')
json.dump(IDX, open(od + '/index.json', 'w'), indent=1, ensure_ascii=False)
t = ''
for typ, head in (('Starship', 'Starships'), ('Vehicle', 'Vehicles'), ('Creature', 'Creatures')):
    t += f'== {head} ==\n' + ('Squadron designations count starships and vehicles together. ' if typ == 'Starship' else 'A vehicle can be in a squadron too: see [[Squadron designation]]. ' if typ == 'Vehicle' else '') + '\n{| class="wikitable sortable card-group"\n! Group !! Cards !! Light !! Dark !! Rule\n|-\n' + '\n|-\n'.join(sec[typ]) + '\n|}\n\n'
open(od + '/hub_sections.wiki', 'w').write(t.replace(' \n{|', '\n{|').replace('==\n\n{|', '==\n{|'))
print('infobox pages', len(J), collections.Counter(map(len, J.values())), 'groups', len(IDX), 'families', len(SF))
if '--live' in sys.argv:
    from api import q
    os.makedirs(od + '/existing', exist_ok=True); base = {}
    r = q(action='query', prop='revisions', rvprop='ids|content', rvslots='main', titles='|'.join(X_))
    for p in r['query']['pages']:
        x = p['revisions'][0]['slots']['main']['content']; n = p['title']; assert x.count('== See also ==') == 1, n
        s = refs(X_[n]['text'])
        if n == 'Creature': assert 'name="ar-rulings"' not in x
        y = x.replace('== See also ==\n', s + '\n\n== See also ==\n').replace('== See also ==\n* ', '== See also ==\n* [[Card groups]] · ')
        assert '[[Card groups]]' in y, n
        y = y.rstrip() + '\n[[Category:Card groups]]\n'; base[n] = p['revisions'][0]['revid']
        open(f'{od}/existing/{n}.wiki', 'w').write(y)
    json.dump(base, open(od + '/existing/base_revids.json', 'w'), indent=1); print(base)
