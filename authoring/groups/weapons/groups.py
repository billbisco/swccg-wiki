'''Weapon and device groups (blaster, rifle, cannon, tractor beam, ...): which version pages belong to which group.
Rule (Decipher Glossary Supplement, 29 January 2002, "characteristics" and List Of Characteristics; Players Committee
Advanced Rulebook 2023, Appendix D, Identifying Cards): the word is in the title or game text of the weapon and means the
weapon itself. Decipher also counts the lore; the 2023 rulebook does not. A lore-only group counts here when
groups_decisions.json "lore" accepts it, and the page marks it. Every version page is judged on its own text; a page
with no text of its own follows its own set, then its family; a Japanese page follows the first printing.
  python3 groups.py review    lore mentions still without a decision'''
import sys, os, json, re, collections
os.environ.setdefault('CH_DATA', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'characteristics', 'data'))
sys.path.insert(0, os.environ.get('CH_TOOLS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'characteristics')))
from common import *
from gen import sentences, note_for  # noqa: F401
HERE = os.path.dirname(os.path.abspath(__file__))
DEC = json.load(open(os.path.join(HERE, 'groups_decisions.json'), encoding='utf-8'))
def clean(s):
    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", '', s or '', flags=re.S)
    s = re.sub(r"\{\{!\}\}", '|', s)
    s = re.sub(r"\[\[(?:[^\]\[|]*\|)?([^\]\[]*)\]\]", r'\1', s)
    return re.sub(r'\s+', ' ', re.sub(r"'''?|<[^>]+>", '', s).replace('&lt;', '<').replace('&gt;', '>')).strip()
def txt(c, f):
    t = clean(c.get(f) or c.get('printed_' + f))
    return '' if re.match(r'\W*(not preserved|blank\.?$)', t, re.I) else t
def tl(c): return re.sub(r'\s*\((?:V|AI|ALT|Light|Dark|Unlimited|Revised|[^)]*Two-Player[^)]*)\)', '', norm(c.get('title')))
def W(s): return re.compile(r'(?<![\w-])(?:' + s + r')(?![\w-])', re.I)
G_ = collections.OrderedDict()
def add(key, typ, rx=None, gt=None, page=None, plural=None, not_gt=None):
    G_[key] = dict(key=key, type=typ, rx=W(rx) if rx else None, gt=re.compile(gt, re.I) if gt else None, not_gt=not_gt,
                   page=page or key[0].upper() + key[1:], plural=plural or key + 's')
WP, DV = 'Weapon', 'Device'
add('blaster', WP, r'blasters?', page='Blaster (group)')
add('blaster rifle', WP, r'blaster rifles?', page='Blaster rifle (group)')
add('rifle', WP, r'rifles?')
add('DH-17 blaster', WP, r'DH-17 blaster(?: pistol)?', page='Blaster (group)#DH-17 blaster')
add('lightsaber', WP, r'lightsabers?')
add('cannon', WP, r'cannons?')
add('laser cannon', WP, r'laser cannons?')
add('ion cannon', WP, r'ion cannons?', page='Ion cannon (group)')
add('turbolaser battery', WP, r'turbolaser batter(?:y|ies)', page='Turbolaser battery (group)', plural='turbolaser batteries')
add('superlaser', WP, r'superlasers?', page='Superlaser (group)')
add('missile', WP, r'missiles?')
add('proton torpedoes', WP, r'proton torpedo(?:es)?', page='Proton torpedoes (group)', plural='proton torpedoes')
add('bowcaster', WP, r'bowcasters?', page='Bowcaster (group)')
add('electropole', WP, r'electropoles?', page='Electropole (group)')
add('Ewok weapon', WP, r'Ewok', gt=r'^Ewok weapon\.$')
add('Jawa weapon', WP, r'Jawa', gt=r'^Jawa weapon\.$')
add('seeker', WP, r'seekers?')
add('mine', WP, r'mines?')
add('repeating weapon', WP, gt=r'\bmay (?:be )?fired? repeatedly\b')
add('long-range weapon', WP, gt=r'\badjacent site|\bsites? away\b|\brelated system\b|\brelated interior site\b|\bsystem (?:it|Death Star II) orbits\b', not_gt=DEC['long_range_not'])
add('tractor beam', DV, r'tractor beams?', page='Tractor beam (group)')
add('comlink', DV, r'comlinks?', page='Comlink (group)')
GSUB = {x['cardId']: (x.get('cardSubtype') or '').replace('_', ' ').capitalize() for x in json.load(open(os.path.join(DATA, 'card_blueprint_database.json'))) if x['cardCategory'] == 'WEAPON'}
ALL = [json.loads(l) for l in open(os.path.join(DATA, 'wiki_cards.jsonl'), encoding='utf-8')]
WD = {k: [c for c in l if c.get('type') in (WP, DV)] for k, l in FAM.items()}
WD = {k: l for k, l in WD.items() if l}
FOR = collections.defaultdict(list)
for c in ALL:
    if c.get('language') and c.get('type') in (WP, DV): FOR[famkey(c)].append(c)
def evidence(c, g):
    '''[(field, words)] on one page that put it in the group'''
    if c.get('type') != g['type']: return []
    t = tl(c); ev = []
    if g['rx'] and g['rx'].search(t): ev.append(('title', t))
    if g['gt'] and not (g['not_gt'] and t in g['not_gt']):
        for s in sentences(txt(c, 'game_text')):
            if g['gt'].search(s): ev.append(('game text', s))
    d = DEC['lore'].get(g['key'], {}).get(t)
    if d and d['count']:
        for s in sentences(txt(c, 'lore')):
            if g['rx'].search(s): ev.append(('lore', s))
    r = DEC['ruling'].get(g['key'], {}).get(t)
    if r: ev.append(('ruling', r))
    return ev
def decide(l, foreign, g):
    '''({page: evidence}, [pages out]) for the pages of one family'''
    ev = {c['page']: evidence(c, g) for c in l}
    yes, no = {}, []
    for c in l:
        p = c['page']
        if ev[p]: yes[p] = ev[p]; continue
        f = 'game_text' if g['gt'] else 'lore'
        if not txt(c, f):                       # the page lacks the field: own set, then family
            mates = [m for m in l if m is not c and m.get('set') == c.get('set') and txt(m, f)] or [m for m in l if m is not c and txt(m, f)][:1]
            hit = [e for m in mates for e in ev[m['page']] if e[0] in ('lore', 'game text')]
            if hit: yes[p] = [('as ' + mates[0]['page'], hit[0][1])]; continue
        no.append(p)
    first = l[0]['page'] if l else None
    for c in foreign:
        p = c['page']
        if c['language'] == 'ja' or not (txt(c, 'lore') and txt(c, 'game_text')):
            if first in yes: yes[p] = [('as ' + first, '')]
            continue
        e = evidence(c, g)
        if e: yes[p] = e
        else: no.append(p)
    return yes, no
def rows(key):
    '''table rows of one group, one per card family'''
    g = G_[key]; out = []; part = []
    for fk, l in WD.items():
        yes, no = decide(l, [], g)
        if not yes: continue
        head = l[0]; hs = head.get('set')
        allsets = sorted({c.get('set') for c in l if c.get('set') == hs or not REPRINT.search(c.get('set') or '')}, key=setdate)
        sets = sorted({c.get('set') for c in l if c['page'] in yes}, key=setdate)
        sets = [s for s in sets if s in allsets] or sets[:1]
        evs = collections.OrderedDict()
        for c in l:
            for f, s in yes.get(c['page'], []):
                if not f.startswith('as '): evs.setdefault(f, [])
                if not f.startswith('as ') and s not in evs[f]: evs[f].append(s)
        out.append(dict(fam=fk, head=head['page'], title=norm(head.get('title')).replace(' (V)', ''), side=head.get('side'), sub=subtype(head), sets=sets,
                        partial=[s for s in allsets if s not in sets], ev=evs, gids=sorted(set().union(*[gids(c) for c in l])), lore_only=set(evs) == {'lore'}))
        if no: part.append((fk, no))
    out.sort(key=lambda r: (setdate(r['sets'][0]), r['title'].lower(), r['side'] != 'Light'))
    return out, part
def subtype(c):
    s = clean(c.get('subtype'))
    if s in ('', 'Weapon'): s = next((clean(m.get('subtype')) for m in WD.get(famkey(c), []) if clean(m.get('subtype')) not in ('', 'Weapon')), s)
    s = re.sub(r'\s*W?/?\s*Weapon$', '', s).strip(' /')
    if c.get('type') == DV: return 'Device'
    if not s or s.lower() == 'weapon':                          # Virtual Block pages name no subtype: take GEMP's
        s = next((GSUB[i] for m in WD.get(famkey(c), []) for i in sorted(gids(m)) if GSUB.get(i)), '') or DEC['subtype'].get(tl(c), '').split(' ')[0]
    return (s or 'Weapon') + (' weapon' if s else '')
def perm():
    '''characters, starships and vehicles with a permanent weapon: [(family key, page, weapon name)]'''
    o = collections.OrderedDict()
    for fk, l in FAM.items():
        for c in l:
            if c.get('type') in (WP, DV): continue
            for m in re.findall(r"(?i:permanent weapons? (?:is|are)) ([^(.;:]{3,60}?)(?= \(|\.|;|:| \[)", clean(c.get('game_text'))):
                m = re.sub(r'^[•*◊<>\s]+|^an? ', '', m).strip()
                if re.match(r'(captured|forfeit|lost|destiny)', m): continue
                o.setdefault((fk, m.lower().replace("’", "'")), dict(fam=fk, name=m, pages=[], sets=set()))
                o[(fk, m.lower().replace("’", "'"))]['pages'].append(c['page']); o[(fk, m.lower().replace("’", "'"))]['sets'].add(c.get('set'))
    return list(o.values())
if __name__ == '__main__' and sys.argv[1:] == ['review']:
    for k, g in G_.items():
        if not g['rx'] or g['key'] in ('Ewok weapon', 'Jawa weapon'): continue
        seen = set()
        for fk, l in WD.items():
            for c in l:
                if c['type'] != g['type'] or g['rx'].search(tl(c)): continue
                for s in sentences(txt(c, 'lore')):
                    if g['rx'].search(s) and tl(c) not in DEC['lore'].get(k, {}) and (tl(c), k) not in seen:
                        seen.add((tl(c), k)); print(f"{k} | {tl(c)} | {s}")
