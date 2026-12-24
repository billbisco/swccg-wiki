'''#1741: link characteristic words on card pages (Characteristics list first, else first lore mention that gives it).'''
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import *
from gen import _plain
WORDS = list(DEC)
def target(w): return w[0].upper() + w[1:]
K = {w: cfg(w) for w in WORDS}
if os.environ.get('LINK_MODE') == 'species':
    import species as _sp
    WORDS = [w for w in sorted(_sp.ENUM) if os.path.exists(os.path.join(os.path.dirname(DATA), 'spages', w + ' (species).wiki'))]
    def target(w): return w + ' (species)'
    K = {}
    for w in WORDS: _sp.setup(w); K[w] = cfg(w)
def field_span(text, name):
    m0 = re.search(r'\{\{Card\s*\n', text)
    if not m0: return None
    m = re.compile(r'^\|' + name + r'=(.*?)(?=^\|\w+=|^\}\})', re.M | re.S).search(text, m0.start())
    return (m.start(1), m.end(1)) if m else None
def masked(s):
    '''blank out [[...]], <ref>...</ref>, {{...}}, <!-- --> and html tags (same length) so matches inside them are skipped'''
    o = list(s)
    for rx in (r'<ref[^>]*/>', r'<ref[^>]*>.*?</ref>', r'\[\[.*?\]\]', r'\{\{.*?\}\}', r'<!--.*?-->', r'<[^>]+>'):
        for m in re.finditer(rx, s, re.S):
            for i in range(m.start(), m.end()): o[i] = '\0'
    return ''.join(o)
def mk(w, shown):
    t = target(w)
    return f'[[{t}]]' if shown == t else f'[[{t}|{shown}]]'
def link_list(text, w):
    sp = field_span(text, 'characteristics')
    if not sp: return None
    seg = text[sp[0]:sp[1]]; k = K[w]
    if re.search(r'\[\[' + re.escape(target(w)) + r'[|\]]', seg, re.I): return 'already'
    for m in re.finditer(r'^(\*\s*)([^\n]*)$', seg, re.M):
        body = m.group(2)
        hm = re.match(r"([^<(—;,\[\]{}\n]+?)(?=\s*(?:<ref|\(|—|-\s|;|,|$))", body)
        if not hm: continue
        head = hm.group(1).strip()
        if '[[' in head: continue
        mm = k['rx'].fullmatch(head)
        if not mm or (k['neg'] and k['neg'].search(head)): continue
        a = sp[0] + m.start(2) + hm.start(1) + (len(hm.group(1)) - len(hm.group(1).lstrip()))
        return (a, a + len(head), head)
    return None
def lore_ev(c, k):
    return [norm(_plain(s)) for f, s in evidence(c, k) if f == 'lore']
def link_lore(text, w, c):
    sp = field_span(text, 'lore')
    if not sp: return None
    k = K[w]; seg = text[sp[0]:sp[1]]
    if re.search(r'\[\[' + re.escape(target(w)) + r'[|\]]', seg, re.I): return 'already'
    ev = set(lore_ev(dict(c, lore=seg), k))
    if not ev: return None
    ms = masked(seg)
    if k['neg']: ms = k['neg'].sub(lambda m: '\0' * len(m.group(0)), ms)
    for m in k['rx'].finditer(ms):
        if '\0' in m.group(0): continue
        # the raw sentence holding this match must be an evidence sentence
        st = max([0] + [x.end() for x in re.finditer(r'(?<=[.!?”"])\s+', seg[:m.start()])])
        en = re.search(r'(?<=[.!?”"])\s+|$', seg[m.end():]); en = m.end() + (en.start() if en else 0)
        if norm(_plain(cleanb(seg[st:en]))) in ev:
            return (sp[0] + m.start(), sp[0] + m.end(), seg[m.start():m.end()])
    return None
def apply(text, c, words):
    '''returns new text, list of (word, where, shown), list of (word, reason)'''
    done, skip = [], []
    for w in words:
        if c['page'] == target(w): skip.append((w, 'self')); continue
        r = link_list(text, w); where = 'list'
        if r in (None,):
            r = link_lore(text, w, c); where = 'lore'
        if r == 'already': skip.append((w, 'already linked')); continue
        if not r: skip.append((w, 'no list item or lore mention to link')); continue
        a, b, shown = r
        text = text[:a] + mk(w, shown) + text[b:]
        done.append((w, where, shown))
    return text, done, skip
def unlink(new, done):
    for w, where, shown in done:
        new = new.replace(mk(w, shown), shown, 1)
    return new
