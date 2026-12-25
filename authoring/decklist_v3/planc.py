# Plan C (13:08): a complete numbered sheet list (=== Reserve Deck ===) -> grouped "completed deck" table,
# the converter of "2009 Worlds Day 2 Barry Alperstein LS Hidden Base" (dec7/barry_grouped.py) made generic.
import re, collections, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import decklist_outside as DO
LINE = re.compile(r"# (?:\[\[([^\]|]+)(?:\|([^\]]+))?\]\]|\{\{CardLink\|([^|}]+)\|([^|}]*)(?:\|label=([^|}]*))?\}\})\s*$")
ANYLINK = re.compile(r'\[\[([^\]|#:]+)(?:\|([^\]]+))?\]\]')
OPEN_RX = re.compile(r"unconfirmed|not identified|illegible|no wiki page|\[unread\]|\[blank\]|&nbsp;|\?\s*\)|\(V\?\)", re.I)
TALK_RX = re.compile(r"unclear|unconfirmed|illegible|not identified|open question|adjudicat|cannot (?:be )?read", re.I)
LEFT = ["Objective", "Character", "Effect", "Interrupt", "Mission", "Epic Event", "Admiral's Order", "Jedi Test", "Podracer"]
RIGHT = ["Location", "Starship", "Vehicle", "Weapon", "Device", "Creature"]
def label(dest):
    t = re.sub(r"( \((?!V\))[^()]*\))+$", "", dest.replace('•', ''))   # render_grouped.py rule
    if '(Virtual Shields)' in dest and '(V)' not in t: t += ' (V)'
    return t
def ctype(c):
    t = re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]', r'\1', c.get('type') or '').strip()
    return "Admiral's Order" if t.lower().startswith('admiral') else t
def cl(dest, C):
    lab = label(dest)
    s = '{{CardLink|' + dest + '|' + (C[dest].get('image') or '')
    if lab != dest: s += '|label=' + lab
    return s + '}}'
def convert(text, title, C, talk=''):
    """-> (new_text, None) when converted, (None, [reasons]) when the list stays numbered."""
    if '=== Reserve Deck ===\n' not in text: return None, ['no numbered list']
    a = text.index('=== Reserve Deck ===\n')
    m = re.compile(r'^==+ [^=\n]+ ==+\s*$', re.M).search(text, a + 5)
    b = m.start() if m else len(text)
    body = [l for l in text[a:b].split('\n')[1:] if l.strip()]
    why = []; order = []; qty = collections.Counter()
    sm = re.search(r"'''Side:'''\s*\[*(Dark|Light)", text)
    side = sm.group(1) if sm else ('Dark' if re.search(r'\bDS\b', title) else 'Light' if re.search(r'\bLS\b', title) else None)
    for l in body:
        mm = LINE.fullmatch(l.rstrip())
        if not mm: why.append('line not a plain card link: ' + l[:70]); continue
        d = (mm.group(1) or mm.group(3)).strip(); lab = mm.group(2) or mm.group(5) or ''
        c = C.get(d)
        if not c: why.append('not a card page: ' + d); continue
        if '(V)' in lab and '(V)' not in d and '(V)' not in (c.get('title') or '') and 'Virtual' not in (c.get('set') or ''):
            why.append(f'(V) on the sheet but links the Decipher card: {d}')
        if side and c.get('side') in ('Dark', 'Light') and c.get('side') != side:
            why.append(f'{c.get("side")} Side card on a {side} Side deck: {d}')
        if ctype(c) not in LEFT + RIGHT: why.append(f'unknown type {ctype(c)!r}: {d}')
        if not c.get('image'): why.append('card page has no image: ' + d)
        if d not in qty: order.append(d)
        qty[d] += 1
    n = sum(qty.values())
    if n != 60: why.append(f'{n} cards, not 60')
    dl = text[text.find('== Decklist =='):]
    dl = dl[:re.search(r'\n== (?!Decklist)', dl).start()] if re.search(r'\n== (?!Decklist)', dl) else dl
    if OPEN_RX.search(dl): why.append('open reading in the list: ' + OPEN_RX.search(dl).group(0))
    if '== Transcription notes ==' in text: why.append('Transcription notes section')
    if talk and TALK_RX.search(talk): why.append('Talk page note: ' + TALK_RX.search(talk).group(0))
    if why: return None, why
    groups = collections.OrderedDict((t, []) for t in LEFT + RIGHT)
    for d in order:
        groups[ctype(C[d])].append(('' if qty[d] == 1 else f'{qty[d]}x ') + cl(d, C))
    blocks = [["'''" + t + "'''"] + ['* ' + x for x in v] for t, v in groups.items() if v]
    sizes = [len(bl) - 1 for bl in blocks]
    cut = DO.best_cut(sizes)
    col = lambda bs: '\n\n'.join('\n'.join(bl) for bl in bs)
    table = ('{| class="wikitable" style="width:100%;"\n|-\n| style="width:50%; vertical-align:top;" |\n' + col(blocks[:cut]) +
             '\n| style="width:50%; vertical-align:top;" |\n' + col(blocks[cut:]) + '\n|}\n\n')
    rest = text[b:]
    # outside block (until the next level-2 heading): card links -> CardLink
    om = re.match(r'=== Outside the deck[^\n]*\n', rest)
    if om:
        e2 = re.search(r'\n== ', rest); e2 = e2.start() + 1 if e2 else len(rest)
        ob = rest[:e2]
        ob = ANYLINK.sub(lambda m: cl(m.group(1).strip(), C) if m.group(1).strip() in C and C[m.group(1).strip()].get('image') else m.group(0), ob)
        rest = ob + rest[e2:]
    new = text[:a] + table + rest
    # starting card line
    sm = re.search(r"^\* '''Starting Card:''' \[\[([^\]|]+)(?:\|[^\]]+)?\]\]\s*$", new, re.M)
    if sm and sm.group(1) in C and C[sm.group(1)].get('image'):
        new = new[:sm.start()] + "* '''Starting Card:''' " + cl(sm.group(1), C) + new[sm.end():]
    return new, None
