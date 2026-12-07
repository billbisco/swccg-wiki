import json, re, sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from era import load_cards, era, deck_pool
from era2 import decide, in_pool, norm, Index
C, FAM = load_cards(os.environ.get("CARDS", "cards-snap.jsonl")); IX = Index(C)
D2E = json.load(open('deck2event.json')); ED = json.load(open('event-dates.json'))
LINK = re.compile(r'\{\{CardLink\|([^|}]+)\|([^|}]*)((?:\|[^}]*)?)\}\}|\[\[([^\]|#:]+)(?:\|([^\]]+))?\]\]')
def deck_side(t, txt):
    sm = re.search(r"'''Side:'''\s*\[*(Dark|Light)", txt)
    if sm: return sm.group(1)
    if re.search(r'\bDS\b', t): return 'Dark'
    if re.search(r'\bLS\b', t): return 'Light'
    return None
def scope(txt):
    a = txt.find('== Deck info =='); s = txt.find('== Decklist ==')
    if s < 0: return (max(a, 0), max(a, 0))
    b = re.search(r'\n== [^=]+ ==', txt[s + 5:])
    return (a if 0 <= a < s else s, s + 5 + b.start() if b else len(txt))
def scan_page(t, txt):
    m = re.search(r'\[\[Category:(\d{4})\]\]', txt)
    if not m or not ('2008' <= m.group(1) <= '2013'): return None, []
    fm = re.search(r"'''Format:'''\s*(.*)", txt); pool = deck_pool(fm.group(1) if fm else '')
    side = deck_side(t, txt); d = ED.get(D2E.get(t, ''))
    a, b = scope(txt); res = []
    for mm in LINK.finditer(txt, a, b):
        dest = (mm.group(1) or mm.group(4)).strip()
        if mm.group(1):
            lm = re.search(r'\|label=([^|}]*)', mm.group(3) or ''); lab = lm.group(1) if lm else ''
        else: lab = mm.group(5) or ''
        c = C.get(dest)
        if not c: continue
        e = era(c); vlab = e == 'D' and '(V)' in lab and '(V)' not in (c.get('title') or '')
        if e == 'D' and not vlab: continue
        rec = dict(dest=dest, label=lab, era=e, span=[mm.start(), mm.end()], raw=mm.group(0), cardlink=bool(mm.group(1)))
        if not pool:
            if e == 'M' or vlab: rec.update(kind='no-pool', pick=None, why='format has no Virtual pool: ' + (fm.group(1) if fm else '-')); res.append(rec)
            continue
        want = (c.get('title') + ' (V)') if vlab else c.get('title')
        pk, why = decide(IX, c, want, side or c.get('side'), pool, d)
        o = txt.find('=== Outside the deck')
        if pk and pk != dest and C[pk].get('type') == 'Defensive Shield' and c.get('type') != 'Defensive Shield' \
                and not (0 <= o < mm.start()):
            pk, why = None, 'the pool version is a Defensive Shield but the card is in the deck (work#1492: a deck card is the Effect)'
        if pk == dest: continue
        rec.update(kind=('vlabel-' if vlab else '') + e + '->' + pool[0], pick=pk, why=why); res.append(rec)
    return (pool, d), res
if __name__ == '__main__':
    out = open(sys.argv[3], 'w'); cnt = collections.Counter(); pages = collections.Counter()
    for l in open(sys.argv[1]):
        p = json.loads(l)
        info, res = scan_page(p['t'], p['text'])
        if info is None: continue
        cnt['decks'] += 1
        for r in res:
            r['t'] = p['t']; out.write(json.dumps(r, ensure_ascii=False) + '\n')
            cnt[r['kind'] + (' FIX' if r['pick'] else ' UNRESOLVED')] += 1
        if any(r['pick'] for r in res): pages['pages-with-fix'] += 1
    print(json.dumps(dict(sorted(cnt.items())), indent=0), dict(pages))
