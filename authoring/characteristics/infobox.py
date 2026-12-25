'''Infobox data for Template:Card: Species and Characteristic(s) rows on every version page.
  python3 infobox.py <outdir>   -> writes <outdir>/data.json, <outdir>/diff.json and one bucket file per first letter
Families and judgments are those of the characteristic and species pages (gen.py rows, species.py srows); this script
decides page by page: a page counts when its own title, lore or game text gives the word. A page with no lore field
(errata slip, card list) takes the word from the pages of its own set, else from the family; a Japanese page takes it
from the family's first printing; an English reprint page (language=en) is judged on its own printed text. A page that prints its lore without the word does not count (diff.json).'''
import sys, os, json, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import species as S
import gen
from gen import *
WORDS = [w for w in DEC if w not in S.ENUM and not w.startswith('_')]
JP = [json.loads(l) for l in open(os.path.join(DATA, 'wiki_cards.jsonl'), encoding='utf-8')]
JP = [c for c in JP if c.get('language')]
JF = collections.defaultdict(list)
for c in JP: JF[famkey(c)].append(c)
def target(w): return w[0].upper() + w[1:]
def decide(fk, k, r):
    '''{page: reason} for the pages of one family that have the word; list of pages left out'''
    l = [c for c in FAM[fk] if c.get('type') in k['types']]
    l = [dict(c, lore='') if re.match(r'\W*not preserved', clean(c.get('lore')), re.I) else c for c in l]
    rej = k['reject'].get(fk)
    ev = {}
    for c in l:
        e = evidence(c, k)
        if rej: e = [x for x in e if x[0] != 'lore']
        if fk in k['accept'] and not e and mentions(c, k): e = [('accepted', '')]
        ev[c['page']] = e
    yes, no = {}, []
    famlore = any(x[0] == 'lore' for e in ev.values() for x in e)
    for c in l:
        p = c['page']
        if ev[p]: yes[p] = ev[p][0][0]; continue
        mates = [m for m in l if m.get('set') == c.get('set') and m is not c]
        if not c.get('lore'):
            withlore = [m for m in mates if m.get('lore')]
            if any(x[0] == 'lore' for m in withlore for x in ev[m['page']]): yes[p] = 'set lore'; continue
            if not withlore and famlore: yes[p] = 'family lore'; continue
        if not c.get('game_text') and any(x[0] == 'game text' for m in mates for x in ev[m['page']]): yes[p] = 'set game text'; continue
        no.append(p)
    first = l[0]['page'] if l else None
    for c in JF.get(fk, []):
        if c.get('type') and c.get('type') not in k['types']: continue
        p = c['page']
        if c['language'] == 'ja':                       # Japanese text: the same card as the family's first printing
            if first in yes: yes[p] = 'Japanese, as ' + first
            continue
        d = dict(c, lore=c.get('lore') or c.get('printed_lore'), game_text=c.get('game_text') or c.get('printed_game_text'))
        e = evidence(d, k)                              # English reprint editions (language=en): their own text
        if rej: e = [x for x in e if x[0] != 'lore']
        if fk in k['accept'] and not e and mentions(d, k): e = [('accepted', '')]
        if e: yes[p] = e[0][0]
        elif not d['lore'] and first in yes: yes[p] = 'reprint, as ' + first
        else: no.append(p)
    return yes, no
def build():
    chars, spec, why, diff = collections.defaultdict(list), collections.defaultdict(list), {}, []
    for w in sorted(WORDS, key=str.lower):
        k = cfg(w)
        for r in rows(w)[0]:
            y, n = decide(r['fam'], k, r)
            for p, x in y.items(): chars[p].append(w); why[p + '|' + w] = x
            diff += [(w, r['head'], p) for p in n]
    for w in sorted(S.ENUM, key=str.lower):
        keep = S.srows(w)[0]; k = cfg(w)
        for r in keep:
            y, n = decide(r['fam'], k, r)
            for p, x in y.items(): spec[p].append(w); why[p + '|' + w] = x
            diff += [(w, r['head'], p) for p in n]
    return chars, spec, why, diff
from rowdata import rowdata, OBJ
SHOW = ('species', 'chars', 'when', 'droid', 'gender', 'attrs')
def row(d):
    a = ['d%d=%s' % x for x in enumerate(d['droid'], 1)] + (['r=1'] if d['runit'] else []) + (['sec=1'] if 'Security Patrol' in d['droid'] else [])
    a += ['s%d=%s' % x for x in enumerate(d['species'], 1)]
    for i, w in enumerate(d['chars'], 1):
        a.append(f'c{i}={w}')
        if d['kinds'].get(w): a.append(f'n{i}=' + ', '.join(d['kinds'][w]))
    for i, (lab, ws) in enumerate(d['when'], 1):
        a.append(f'w{i}={lab}'); a += [f'w{i}c{j}={x}' for j, x in enumerate(ws, 1)]
    if d['gender']: a.append('g=' + d['gender'])
    a += ['a%d=%s' % (i, x[1]) for i, x in enumerate(d['attrs'], 1)]
    return '{{Card characteristic row|part={{{part|}}}' + ''.join('|' + x for x in a) + '}}'
def alldata():
    chars, spec, why, diff = build()
    o = {}
    for c in list(P.values()) + JP:
        if c.get('type') != 'Character': continue
        d = rowdata(c, spec.get(c['page'], []), chars.get(c['page'], []))
        if any(d[k] for k in SHOW): o[c['page']] = d
    lack = sorted((set(chars) | set(spec)) - set(o))
    assert not lack, lack                                            # every page of the characteristic and species tables has a row
    return o, why, diff
def bucket(p): return p[0].upper() if p[0].upper() in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' else ('0' if p[0].isdigit() else None)
HEAD = "<includeonly>{{#switch:{{{page|}}}\n"
def btext(b, d):
    g = collections.OrderedDict()
    for p in sorted(d): g.setdefault(d[p], []).append(p)
    o = [('|' + '\n|'.join(x.replace('=', '{{=}}') for x in ps) + '=' + r) for r, ps in sorted(g.items(), key=lambda x: x[1][0])]
    return (HEAD + '\n'.join(o) + "\n|#default=\n}}</includeonly><noinclude>\nSpecies and characteristics of the card pages whose title starts with " + b + ", for [[Template:Card characteristic/data]]. "
            "Generated from card data by swccg-wiki <code>authoring/characteristics/infobox.py</code>; regenerate rather than edit by hand. When a card page is created or moved, add its title here.\n\n[[Category:Templates]]\n</noinclude>")
if __name__ == '__main__':
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    data, why, diff = alldata()
    B, odd = collections.defaultdict(dict), []
    for p, d in data.items():
        if bucket(p) is None: odd.append(p); continue
        B[bucket(p)][p] = row(d)
    json.dump(data, open(os.path.join(od, 'data.json'), 'w'), indent=0, ensure_ascii=False)
    json.dump(dict(why=why, diff=diff, odd=odd), open(os.path.join(od, 'diff.json'), 'w'), indent=0, ensure_ascii=False)
    for b, d in B.items(): open(os.path.join(od, 'bucket_' + b + '.wiki'), 'w', encoding='utf-8').write(btext(b, d))
    n = collections.Counter(k for d in data.values() for k in SHOW if d[k])
    print('pages', len(data), dict(n), 'odd titles', odd, 'buckets', len(B), 'max', {k: max(len(d[k]) for d in data.values()) for k in SHOW if k != 'gender'})
    print('objective lines', collections.Counter(re.sub(r'.*\|(.*)\]\]', r'\1', l) for d in data.values() for l, _ in d['when']))
    print(collections.Counter(re.sub(r', as .*', '', v) for v in why.values()))
