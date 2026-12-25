'''Differences between the group pages and swccg-gemp keywords / Players Committee card data, per card title and group.
  python3 gcross.py [out.json]   GEMP: card_blueprint_database.json; permanent weapons are read from the card classes (GEMP_SRC).'''
import groups as g, json, os, sys, re, collections
DB = {x['cardId']: x for x in json.load(open(os.path.join(g.DATA, 'card_blueprint_database.json')))}
KW = {'blaster': {'BLASTER', 'BLASTER_RIFLE', 'DH17_BLASTER'}, 'blaster rifle': {'BLASTER_RIFLE'}, 'rifle': {'RIFLE', 'BLASTER_RIFLE'}, 'DH-17 blaster': {'DH17_BLASTER'},
      'lightsaber': {'LIGHTSABER'}, 'cannon': {'CANNON', 'ION_CANNON', 'LASER_CANNON', 'AT_AT_CANNON'}, 'laser cannon': {'LASER_CANNON'}, 'ion cannon': {'ION_CANNON'},
      'turbolaser battery': {'TURBOLASER_BATTERY'}, 'missile': {'MISSILE'}, 'proton torpedoes': {'PROTON_TORPEDOES'}, 'bowcaster': {'BOWCASTER'}, 'electropole': {'ELECTROPOLE'},
      'Ewok weapon': {'EWOK_WEAPON'}, 'Jawa weapon': {'JAWA_WEAPON'}, 'seeker': {'SEEKER'}, 'mine': {'MINE'}, 'tractor beam': {'TRACTOR_BEAM'}}
TITLE = {'superlaser': lambda t: t.startswith('Superlaser'), 'comlink': lambda t: 'comlink' in t.lower()}
PCW = {'blaster', 'blaster rifle', 'rifle', 'DH-17 blaster', 'lightsaber', 'cannon', 'laser cannon', 'ion cannon', 'turbolaser battery', 'missile', 'proton torpedoes'}
def run():
    mine = collections.defaultdict(set); known = {}
    for fk, l in g.WD.items():
        for k, gr in g.G_.items():
            y, _ = g.decide(l, [], gr)
            for c in l:
                for i in g.gids(c):
                    known.setdefault(i, c['page'])
                    if c['page'] in y: mine[i].add(k)
    gd, pd = collections.defaultdict(list), collections.defaultdict(list); n = p = 0
    for i, pg in known.items():
        if i in DB and DB[i]['cardCategory'] in ('WEAPON', 'DEVICE'):
            n += 1; kw = set(DB[i].get('keywords', []))
            for k in g.G_:
                if k in KW: a = bool(KW[k] & kw)
                elif k in TITLE: a = TITLE[k](DB[i]['title'])
                else: continue
                if a != (k in mine[i]): gd[(DB[i]['title'], k, 'GEMP only' if a else 'wiki only')].append(i)
        if i in g.PJ:
            p += 1; ch = g.PJ[i][1]
            for k in PCW:
                a = k.lower() in ch
                if a != (k in mine[i]): pd[(g.PJ[i][0], k, 'PC only' if a else 'wiki only')].append(i)
    return known, n, p, gd, pd
if __name__ == '__main__':
    known, n, p, gd, pd = run()
    print('ids', len(known), 'in GEMP', n, 'in PC data', p)
    for d in (gd, pd):
        print('---', len(d)); [print(*k, v, sep=' | ') for k, v in sorted(d.items(), key=lambda x: (x[0][2], x[0][1], x[0][0]))]
    if sys.argv[1:]: json.dump(dict(gemp=[list(k) + [v] for k, v in sorted(gd.items())], pc=[list(k) + [v] for k, v in sorted(pd.items())]), open(sys.argv[1], 'w'), indent=1, ensure_ascii=False)
