# Era-version sweep (2008-2013 decklists): find Virtual card links whose version is not the one in the event's pool.
import json, re, sys, collections
MON = {m: i + 1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
def pdate(s):
    """'by 21 July 2012' -> ('2012-07-21', True); '7 December 2009' -> (.., False); '2014' -> ('2014', False)"""
    if not s or s == 'None': return None, False
    by = s.strip().lower().startswith('by')
    m = re.search(r'(\d{1,2}) ([A-Z][a-z]+) (\d{4})', s)
    if m and m.group(2) in MON: return f'{m.group(3)}-{MON[m.group(2)]:02d}-{int(m.group(1)):02d}', by
    m = re.search(r'([A-Z][a-z]+) (\d{4})', s)
    if m and m.group(1) in MON: return f'{m.group(2)}-{MON[m.group(1)]:02d}', by
    m = re.search(r'\d{4}', s)
    return (m.group(0), by) if m else (None, False)
def era(c):
    s = c.get('set') or ''
    if s.startswith('Virtual Block') or s == 'Virtual Shields': return 'L'
    if re.match(r'Virtual Set \d+: ', s) or s == 'Virtual Set: Defensive Shields': return 'O'
    if s.startswith('Virtual Set'): return 'M'
    return 'D'
def ovs_num(c):
    m = re.match(r'Virtual Set (\d+): ', c.get('set') or '')
    return int(m.group(1)) if m else (0 if c.get('set') == 'Virtual Set: Defensive Shields' else None)
def vb_num(c):
    m = re.match(r'Virtual Block (\d+)', c.get('set') or '')
    return int(m.group(1)) if m else (0 if c.get('set') == 'Virtual Shields' else None)

def load_cards(path):
    C = {}
    for l in open(path):
        c = json.loads(l); C[c['page']] = c
    fam = collections.defaultdict(list)
    for c in C.values():
        if c.get('versions'): fam[c['versions']].append(c)
    return C, fam

def deck_pool(fmt):
    m = re.search(r'Original VS(\d+)', fmt)
    if m: return ('O', int(m.group(1)), None)
    m = re.search(r'Virtual Block (\d+)\.(\d+)', fmt)
    if m: return ('L', int(m.group(1)), int(m.group(2)))
    return None

def is_variant(c):
    p = c['page']
    return bool(re.search(r'\((AI|ALT|Japanese|Foil|Oversized)\)', p))

def pick(c0, fam, side, pool, date):
    """The version of c0's family in the event's pool. Returns (page, why) or (None, reason)."""
    era_want, num, rel = pool
    cands = [c for c in fam if c.get('side') == side and era(c) == era_want and not is_variant(c)]
    if era_want == 'O':
        cands = [c for c in cands if (ovs_num(c) or 0) <= num]
    else:
        cands = [c for c in cands if (vb_num(c) is not None and vb_num(c) <= num)]
    if not cands: return None, 'no version in the pool'
    # dated choice: base pages (no Errata) are in the pool from the set; errata/remaster pages need date <= event
    ok = []
    for c in cands:
        d, by = pdate(c.get('released'))
        late = re.search(r'\((Errata|Remastered)', c['page'][len(c['page'].split(' (')[0]):])
        if late:
            if not d: continue
            if date and len(d) == 10 and d <= date: ok.append((d, c))
            elif date and not by and d > date: continue
            elif date and by and d > date: continue
        else:
            ok.append(('0000', c))
    if not ok: return None, 'no version dated by the event'
    ok.sort(key=lambda x: x[0])
    best = ok[-1][0]
    top = [c for d, c in ok if d == best]
    if len(top) != 1: return None, 'ambiguous: ' + ' / '.join(c['page'] for c in top)
    return top[0]['page'], best
