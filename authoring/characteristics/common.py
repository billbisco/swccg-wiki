'''Characteristic pages (Smuggler, Spy, Thief, ...): shared helpers. swccg-guild/work#1571.
DATA dir: env CH_DATA (default ./data next to this file):
  wiki_cards.jsonl  every page using {{Card}} with all infobox fields (dump.py)
  gemp_kw.json      swccg-gemp Keyword per gempId (gemp_kw.py)
  Light.json, Dark.json   swccgpc/swccg-card-json (PC card data; field front.characteristics)
  famorder.json, setpage.json  (fetch.py)
Rule: Advanced Rulebook (2023), Appendix D, Characteristics / The Rule Of Three (pp. 176-178): only characters; the word
appears (whole, or plural/possessive) in title, lore, subtype or game text, and the context refers to the card itself.'''
import os, re, json, collections
DATA = os.environ.get('CH_DATA', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'))
def _j(n, d=None):
    p = os.path.join(DATA, n)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else d
C = [json.loads(l) for l in open(os.path.join(DATA, 'wiki_cards.jsonl'), encoding='utf-8')]
C = [c for c in C if not c.get('language')]          # Japanese / other-language articles are publications of English cards
P = {c['page']: c for c in C}
G = _j('gemp_kw.json', {})
PJ = {}
for f in ('Light', 'Dark'):
    for x in (_j(f + '.json', {'cards': []})['cards']):
        ch = set((x.get('front') or {}).get('characteristics') or []) | set((x.get('back') or {}).get('characteristics') or [])
        PJ[x.get('gempId')] = (x['front']['title'], {c.lower() for c in ch})
ORD = _j('famorder.json', {})
SETPAGE = _j('setpage.json', {})
def clean(s):
    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", '', s or '', flags=re.S)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r'\1', s)
    s = re.sub(r"\{\{!\}\}", '|', s)
    return re.sub(r"'''?|<[^>]+>", '', s).replace('&lt;', '<').replace('&gt;', '>').strip()
def cleanb(s):
    '''clean() but keeps bold/italic markup as printed (lore boldface, #72)'''
    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", '', s or '', flags=re.S)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r'\1', s)
    s = re.sub(r"\{\{!\}\}", '|', s)
    return re.sub(r"<[^>]+>", '', s).replace('&lt;', '<').replace('&gt;', '>').strip()
def norm(t): return re.sub(r'\s+', ' ', re.sub(r"''+|•|<[^>]+>", '', t or '')).strip()
def famkey(c):
    m = re.match(r'\{\{Card versions/(.*?)\}\}', c.get('versions') or '')
    return m.group(1) if m else '#' + c['page']
FAM = collections.defaultdict(list)
for c in C: FAM[famkey(c)].append(c)
for k, l in FAM.items():
    o = ORD.get(k, [])
    l.sort(key=lambda c: (o.index(c['page']) if c['page'] in o else 999, len(c['page']), c['page']))
def gids(c):
    out = set()
    for f in ('gemp_id', 'card_uid'):
        m = re.match(r'^(\d+)_0*(\d+)', (c.get(f) or '').strip())
        if m: out.add(f'{m.group(1)}_{m.group(2)}')
    return out
# Reprint editions: listed only when they are the family's first printing (as in Related sites).
REPRINT = re.compile(r'Unlimited|Revised|Japanese|^Reflections$|Remastered|Oversized|Promotional Foils|Two-Player|Introductory')
_MON = {m: i for i, m in enumerate(['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'], 1)}
def pdate(s):
    s = re.sub(r'<ref.*', '', s or '', flags=re.S)
    m = re.search(r'(\d{1,2}) (\w+),? (\d{4})', s)
    if m and m.group(2).lower() in _MON: return (int(m.group(3)), _MON[m.group(2).lower()], int(m.group(1)))
    m = re.search(r'(\w+) (\d{1,2}),? (\d{4})', s)
    if m and m.group(1).lower() in _MON: return (int(m.group(3)), _MON[m.group(1).lower()], int(m.group(2)))
    m = re.search(r'(\w+) (\d{4})', s)
    if m and m.group(1).lower() in _MON: return (int(m.group(2)), _MON[m.group(1).lower()], 1)
    return None
SETDATE = {}
for c in C:
    d = pdate(c.get('released'))
    if d and c.get('set') and (c['set'] not in SETDATE or d < SETDATE[c['set']]): SETDATE[c['set']] = d
for n in range(1, 6): SETDATE['Virtual Block %d' % n] = (2009, 9, n)   # set pages give only "2009"; keep block order (as Related sites)
for s, d in (_j('setdate.json', {}) or {}).items():
    if d: SETDATE[s] = tuple(d)
def setdate(s): return (SETDATE.get(s or '', (9999, 0, 0)), s or '')
def setlink(s):
    t = SETPAGE.get(s, s)
    return f'[[{t}|{s}]]' if t != s else f'[[{s}]]'
