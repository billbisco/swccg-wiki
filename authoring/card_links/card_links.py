'''Card:<GEMP id> addresses on wiki.swccg.com: check and repair.
GEMP's "Go to Wiki Page" opens index.php?title=Card:<id>. Each Card:<id> page forwards to the article of that card version,
so every id GEMP can load needs one, and it must land on the right article.

  python3 card_links.py --gemp <swccg-gemp checkout> --cards <wiki_cards.jsonl>           check; exit 1 on a problem
  python3 card_links.py --gemp ... --cards ... --fix                                      also write what is missing or wrong
wiki_cards.jsonl: a fresh dump from ../characteristics/dump_wk.py (one line per card article).

Where an id should land, in this order:
  1. the article whose infobox GEMP ID (gemp_id, else card_uid, or gemp_id2) is this id; with several, the current address if
     it is one of them, else the newest;
  2. overrides.tsv (id, article, reason): versions no article claims, matched by hand or by text;
  3. for <id>ai (alternate image): the newest (ALT) or (AI) article of that card in that set;
  4. the address it has now, when that is a live card article;
  5. for a new id nobody claims: its alias in blueprintMapping.txt, its base id (o, d, ai endings), or the only article
     with the same title and side. Anything else is reported for a person to decide.
'''
import sys, os, re, json, argparse, collections, html
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'characteristics'))
HERE = os.path.dirname(os.path.abspath(__file__))
def gemp_ids(root):
    '''every id GEMP can show: card classes, blueprintMapping aliases, alternate images (<id>ai). Back sides use the front id.'''
    ids = set(); base = os.path.join(root, 'src/gemp-swccg-cards/src/main')
    lst = os.path.join(root, 'cards.txt')                       # optional list of class paths (sparse checkouts)
    names = open(lst).read().split('\n') if os.path.exists(lst) else [f for _, _, fs in os.walk(os.path.join(base, 'java')) for f in fs]
    for f in names:
        m = re.search(r'(?:^|/)Card(\d+)_0*(\d+)(\w*)\.java$', f.strip())
        if m and '_BACK' not in m.group(3): ids.add(f'{m.group(1)}_{m.group(2)}{m.group(3)}')
    alias = {}
    for l in open(os.path.join(base, 'resources/blueprintMapping.txt'), encoding='utf-8'):
        if ',' in l and l[0] != '#':
            a, b = l.strip().split(',')[:2]
            if not a.endswith('_BACK'): alias[a] = b
    ids |= set(alias)
    js = open(os.path.join(root, 'src/gemp-swccg-async/src/main/web/js/gemp-016/cards/CardImages.js'), encoding='utf-8').read()
    ids |= set(re.findall(r'["\'](\d+_\d+ai)["\']\s*:', js))
    return ids - closed_ids(root, ids), alias
def closed_ids(root, ids):
    '''ids of GEMP's own sets (5xx) that belong to a part of GEMP which is not open to players yet. Its file says "ready": false.
    These cards have no article; once the file says true, the check asks for their addresses.'''
    folder, sets = os.path.join(root, 'src/gemp-swccg-server/src/main/resources/story'), set()
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        t = open(os.path.join(folder, f), encoding='utf-8').read()
        if f.endswith('.json') and json.loads(t).get('ready') is False: sets |= set(re.findall(r'"(5\d\d)_\d+"', t))
    return {i for i in ids if i.split('_')[0] in sets}
BASE = {}      # id -> revision of its address page as read; sent with the save, so a newer edit is never overwritten
def addresses(wk):
    '''{id: article or None when dead}, by reading the whole Card: namespace'''
    ns = [k for k, v in wk.call(action='query', meta='siteinfo', siprop='namespaces')['query']['namespaces'].items() if v.get('name') == 'Card'][0]
    out, c = {}, {}
    while True:
        r = wk.call(action='query', generator='allpages', gapnamespace=ns, gaplimit=500, prop='revisions', rvprop='ids|content', rvslots='main', **c)
        for p in r.get('query', {}).get('pages', []):
            if not p.get('revisions'): continue
            BASE[p['title'][5:].replace(' ', '_')] = p['revisions'][0]['revid']
            t = p['revisions'][0]['slots']['main']['content']; m = re.match(r'\s*#REDIRECT\s*:?\s*\[\[\s*:?(.*?)\s*\]\]', t, re.I)
            out[p['title'][5:].replace(' ', '_')] = m.group(1).replace('_', ' ') if m else ''
        if 'continue' not in r: return out
        c = r['continue']
def load(path):
    W = {}
    for l in open(path, encoding='utf-8'):
        c = json.loads(l)
        if c.get('language') != 'ja': W[c['page']] = c
    return W
_M = 'january february march april may june july august september october november december'.split()
def when(c):
    m = re.search(r'(?:(\d{1,2}) )?(\w+)? ?(\d{4})', re.sub(r'<ref.*', '', c.get('released') or '', flags=re.S))
    return (int(m.group(3)), _M.index(m.group(2).lower()) + 1 if (m.group(2) or '').lower() in _M else 0, int(m.group(1) or 0)) if m else (0, 0, 0)
def norm(t): return re.sub(r'[^a-z0-9]', '', re.sub(r"''+|\(v\)|<[^>]+>", '', html.unescape(t or '').lower().replace('é', 'e')))
def expected(ids, alias, W, have, over, titles):
    own = collections.defaultdict(list)
    for c in W.values():
        for x in {(c.get('gemp_id') or c.get('card_uid') or '').strip(), (c.get('gemp_id2') or '').strip()} - {''}:
            own[x.replace('^', 'ai')].append(c['page'])
    byt = collections.defaultdict(list)
    for c in W.values(): byt[norm(c.get('title')), (c.get('side') or '').upper()].append(c['page'])
    fam = collections.defaultdict(list)
    def fk(c): return (re.match(r'\{\{Card versions/(.*?)\}\}', c.get('versions') or c.get('printings') or '') or ['', '#' + c['page']])[1]
    for c in W.values(): fam[fk(c)].append(c)
    def alt(i):                     # <id>ai: the (ALT) / (... AI) article of the same card and set, newest first
        b = one(i[:-2])[0]
        if not b or b not in W: return None
        l = [c for c in fam[fk(W[b])] if c.get('set') == W[b].get('set') and re.search(r'\((?:ALT|(?:[^()]* )?AI(?: \d+)?)\)', c['page'])]
        l = [c for c in l if i[:-2] in ((c.get('gemp_id') or '').strip(), (c.get('card_uid') or '').strip())] or l
        return max(l, key=lambda c: (when(c), -len(c['page'])))['page'] if l else None
    def one(i, deep=0):
        h = have.get(i)
        if own.get(i): return (h if h in own[i] else max(own[i], key=lambda p: (when(W[p]), -len(p)))), 'claims'
        if i in over: return over[i], 'override'
        if i.endswith('ai') and alt(i): return alt(i), 'alternate image'
        if h and h in W: return h, 'kept'
        if deep > 3: return None, ''
        for j in (alias.get(i), re.sub(r'(ai|o\d*|d\d*)$', '', i)):
            if j and j != i:
                p, w = one(j, deep + 1)
                if p: return p, 'as ' + j
        t = titles.get(i); l = byt.get((norm(t[0]), t[1]), []) if t else []
        return (l[0], 'same title') if len(l) == 1 else (None, '')
    return {i: one(i) for i in ids}
def main():
    a = argparse.ArgumentParser(); a.add_argument('--gemp', required=True); a.add_argument('--cards', required=True); a.add_argument('--fix', action='store_true'); a.add_argument('--seconds', type=int, default=0); a.add_argument('--report')
    a = a.parse_args(); import time; t0 = time.time()
    import wkq, urllib.error; wk = wkq.wk; raw = wk.raw
    def retry(*x, **k):             # the tunnel drops a connection now and then; every request here is safe to repeat
        for n in range(6):
            try: return raw(*x, **k)
            except (urllib.error.URLError, ConnectionError) as e:
                if n == 5 or isinstance(e, urllib.error.HTTPError): raise
                time.sleep(3 * (n + 1))
    wk.raw = retry
    ids, alias = gemp_ids(a.gemp); W = load(a.cards); have = addresses(wk)
    over = dict(l.rstrip('\n').split('\t')[:2] for l in open(os.path.join(HERE, 'overrides.tsv'), encoding='utf-8') if '\t' in l and l[0] != '#')
    db = os.path.join(a.gemp, 'src/gemp-swccg-cards/src/main/resources/card_blueprint_database.json')
    titles = {d['cardId']: (d['title'], d['side']) for d in json.load(open(db, encoding='utf-8'))}
    exp = expected(ids, alias, W, have, over, titles); prob = []
    for i in sorted(ids, key=lambda x: ([int(n) for n in re.findall(r'\d+', x)][:2], x)):
        p, why = exp[i]; h = have.get(i)
        if not p: prob.append((i, 'UNDECIDED: no article claims this id and none could be matched', h, None))
        elif p not in W: prob.append((i, 'TARGET GONE: ' + why, h, None))
        elif h is None: prob.append((i, 'MISSING', None, p))
        elif h != p: prob.append((i, 'BLANK' if h == '' else 'DEAD' if h not in W else 'WRONG', h, p))
    extra = [(i, h) for i, h in have.items() if i not in ids and h not in W]
    fixed = 0
    if a.fix:
        for i, k, h, p in prob:
            if not p or (a.seconds and time.time() - t0 > a.seconds): continue
            t = 'Card:' + i
            kw = dict(createonly=1) if h is None else dict(nocreate=1, baserevid=BASE[i])
            r = wk.call(True, action='edit', title=t, text=f'#REDIRECT [[{p}]]', summary='Card address used by GEMP', bot=1, token=wk.token(), **kw)
            rev = r.get('edit', {}).get('newrevid')
            if rev: wk.review(rev); fixed += 1
            else: print('EDIT FAILED', t, r.get('error') or r)
    for x in prob[:60] if a.fix else prob: print(*x, sep=' | ')
    if a.report: json.dump(dict(problems=prob, unclaimed={i: v for i, v in exp.items() if v[1] != 'claims'}, dead_extra=extra), open(a.report, 'w'), indent=0, ensure_ascii=False)
    print('GEMP ids', len(ids), '| addresses', len(have), '| why', dict(collections.Counter(re.sub(r'^as .*', 'as another id', v[1]) or 'undecided' for v in exp.values())))
    print('dead addresses for ids GEMP does not use', len(extra), extra[:5])
    print('problems', len(prob), dict(collections.Counter(x[1].split(':')[0] for x in prob)), '| fixed now', fixed)
    sys.exit(1 if len(prob) > fixed else 0)
if __name__ == '__main__': main()
