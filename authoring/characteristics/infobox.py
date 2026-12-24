'''Infobox data for Template:Card: Species and Characteristic(s) rows on every version page (swccg-guild/work#1753).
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
WORDS = [w for w in DEC if w not in S.ENUM]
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
def covered(c, words):
    '''True when the article's Characteristics list holds nothing beyond the row (and defines no reference)'''
    t = c.get('characteristics') or ''
    if not t.strip(): return False
    if re.search(r'<ref[^>/]*>', t): return False
    t = re.sub(r'<ref[^>]*/>', '', t)
    for ln in t.split('\n'):
        ln = ln.strip()
        if not ln: continue
        if not ln.startswith('*'): return False
        it = norm(clean(ln.lstrip('* ')))
        ok = False
        for w in words:
            k = cfg(w)
            if it.lower() == w.lower() or k['rx'].fullmatch(it): ok = True
        if not ok: return False
    return True
def row(sp, ch, cov):
    a = [f's{i}={w}' for i, w in enumerate(sp, 1)] + [f'c{i}={w}' for i, w in enumerate(ch, 1)]
    return '{{Card characteristic row|part={{{part|}}}' + ('|list=covered' if cov else '') + ''.join('|' + x for x in a) + '}}'
def bucket(p): return p[0].upper() if p[0].upper() in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' else ('0' if p[0].isdigit() else None)
HEAD = "<includeonly>{{#switch:{{{page|}}}\n"
def btext(b, d):
    g = collections.OrderedDict()
    for p in sorted(d): g.setdefault(d[p], []).append(p)
    o = [('|' + '\n|'.join(x.replace('=', '{{=}}') for x in ps) + '=' + r) for r, ps in sorted(g.items(), key=lambda x: x[1][0])]
    return (HEAD + '\n'.join(o) + "\n|#default=\n}}</includeonly><noinclude>\nSpecies and characteristics of the card pages whose title starts with " + b + ", for [[Template:Card characteristic/data]]. "
            "Generated from card data by swccg-wiki <code>authoring/characteristics/infobox.py</code> (swccg-guild/work#1753); regenerate rather than edit by hand. When a card page is created or moved, add its title here.\n\n[[Category:Templates]]\n</noinclude>")
if __name__ == '__main__':
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    chars, spec, why, diff = build()
    allc = dict(P); allc.update({c['page']: c for c in JP})
    data, B, odd = {}, collections.defaultdict(dict), []
    for p in sorted(set(chars) | set(spec)):
        sp, ch = spec.get(p, []), chars.get(p, []); cov = covered(allc[p], sp + ch)
        data[p] = dict(species=sp, chars=ch, covered=cov)
        b = bucket(p)
        if b is None: odd.append(p); continue
        B[b][p] = row(sp, ch, cov)
    json.dump(data, open(os.path.join(od, 'data.json'), 'w'), indent=0, ensure_ascii=False)
    json.dump(dict(why=why, diff=diff, odd=odd), open(os.path.join(od, 'diff.json'), 'w'), indent=0, ensure_ascii=False)
    for b, d in B.items(): open(os.path.join(od, 'bucket_' + b + '.wiki'), 'w', encoding='utf-8').write(btext(b, d))
    print('pages', len(data), 'species', sum(map(len, spec.values())), 'chars', sum(map(len, chars.values())), 'covered', sum(x['covered'] for x in data.values()),
          'max species', max(len(x['species']) for x in data.values()), 'max chars', max(len(x['chars']) for x in data.values()), 'left out', len(diff), 'odd titles', odd, 'buckets', len(B))
    print(collections.Counter(re.sub(r', as .*', '', v) for v in why.values()))
