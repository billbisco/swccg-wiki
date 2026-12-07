# Era-version choice from card data (titles, sets, dates, underlying card). Page names are used only for the
# later-version markers Errata / Remastered / Revised, which #1506's renames keep.
import re, json, collections
from era import pdate, era, ovs_num, vb_num, deck_pool, load_cards
QUAL = {'ref iii': 'reflections iii', 'ds ii': 'death star ii', 'dsii': 'death star ii'}
def norm(s):
    s = re.sub(r'\s+', ' ', (s or '').replace('•', '').replace('’', "'").strip()).casefold()
    for a, b in QUAL.items(): s = s.replace('(' + a + ')', '(' + b + ')')
    return s
def strip(s): return re.sub(r' \((?!v\))[^()]*\)', '', norm(s))
def under(c): 
    m = re.search(r'\[\[([^\]|]+)', c.get('underlying_card') or ''); return norm(m.group(1)) if m else ''
def in_pool(c, pool):
    e, n, _ = pool
    if era(c) != e: return False
    k = ovs_num(c) if e == 'O' else vb_num(c)
    return k is not None and k <= n
VARIANT = re.compile(r'\((AI|ALT|Japanese|Foil|Oversized|Numbered|Premium|Original unnumbered|PC Gallery Text)\)')
def late(c):
    t = c['page']; base = c.get('title') or ''
    return bool(re.search(r'\((?:[^()]*\b)?(Errata|Remastered|Revised)\b[^()]*\)', t))
class Index:
    def __init__(self, C):
        self.by_title = collections.defaultdict(list); self.by_strip = collections.defaultdict(list)
        for c in C.values():
            if era(c) in 'OLM' and not VARIANT.search(c['page']):
                self.by_title[(c.get('side'), norm(c.get('title')))].append(c)
                self.by_strip[(c.get('side'), strip(c.get('title')))].append(c)
def candidates(ix, c, want, side, pool):
    cs = [x for x in ix.by_title.get((side, norm(want)), []) if in_pool(x, pool)]
    if cs: return cs, 'title'
    cs = [x for x in ix.by_strip.get((side, strip(want)), []) if in_pool(x, pool)]
    u = under(c)
    if len({under(x) for x in cs}) > 1 and u:
        cs = [x for x in cs if under(x) == u]
    if len({strip(x.get('title')) + '|' + under(x) for x in cs}) == 1: return cs, 'stripped title'
    return ([], 'no same-title version in the pool') if not cs else ([], 'different cards: ' + ' / '.join(x['page'] for x in cs))
def pick_version(cs, d):
    """The version in force on date d among one card's in-pool versions -> (page, why) / (None, why)."""
    dt = lambda x: pdate(x.get('released'))
    bases = [x for x in cs if not late(x)]; lates = [x for x in cs if late(x)]
    avail = [x for x in lates if dt(x)[0] and d and dt(x)[0] <= d]
    undated = [x for x in lates if not dt(x)[0]]
    if avail:
        avail.sort(key=lambda x: dt(x)[0]); top = avail[-1]
        if any(not dt(x)[0] for x in lates): return None, 'later version without a date: ' + ' / '.join(x['page'] for x in undated)
        return top, f'{top.get("released")} version in force on {d}'
    if undated: return None, 'later version without a date: ' + ' / '.join(x['page'] for x in undated)
    if len(bases) == 1: return bases[0], 'first version (later ones dated after the event)' if lates else 'only version in the pool'
    if not bases and len(lates) == 1 and not d: return None, 'no event date'
    return None, 'several first versions: ' + ' / '.join(x['page'] for x in bases or lates)
def decide(ix, c, want, side, pool, d):
    cs, how = candidates(ix, c, want, side, pool)
    cur_in = in_pool(c, pool) and c in cs
    if not cs: return None, how
    if cur_in: cs = [x for x in cs if x.get('set') == c.get('set')]      # same printing line as the link
    elif len({x.get('set') for x in cs}) > 1:
        sets = {x.get('set') for x in cs if not late(x)}
        if len(sets) > 1: return None, 'versions in several sets: ' + ' / '.join(x['page'] for x in cs)
    top, why = pick_version(cs, d)
    if top is None: return (c['page'], 'ok (in pool; ' + why + ')') if cur_in else (None, why)
    if top is c: return c['page'], 'ok'
    if not cur_in: return top['page'], why + f' (link was {"Modern" if era(c)=="M" else "outside the event pool"})'
    # current is in the pool but another version was chosen: change only when provable
    cd, cby = pdate(c.get('released')); td, _ = pdate(top.get('released'))
    if late(c) and cd and not cby and d and cd > d: return top['page'], why + f' (link was printed {c.get("released")}, after the event)'
    if late(top) and td and d and td <= d and (not late(c) or (cd and td > cd)): return top['page'], why
    return c['page'], 'ok (not provable)'
