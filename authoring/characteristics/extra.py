'''Infobox data beyond the rulebook list of characteristics, for infobox.py (decided page by page from the same card data):
  cond(...)     characteristics a character gains while an objective is (or has been) in play (OBJ below)
  kinds(...)    specialized kinds of trooper and guard (Advanced Rulebook 2023, Appendix D, p. 178)
  droid(...)    droid subtype(s) printed in the box under the picture (swccg-gemp modelTypes, PC card data extraText, |model=)
  female(...)   gender (Appendix D, "Gender": male unless title, lore or game text says otherwise, plus the named cards)
  attrs(...)    defined attributes that are neither characteristics nor subtypes (R-unit, squadron pilot, operative, ...)
Rulings that name cards ("Specific Rulings", Appendix D, p. 177) are in rulings.json.'''
import os, re, json, collections
from common import *
HERE = os.path.dirname(os.path.abspath(__file__))
ALL = [json.loads(l) for l in open(os.path.join(DATA, 'wiki_cards.jsonl'), encoding='utf-8')]
LANG = collections.defaultdict(list)
for c in ALL:
    if c.get('language'): LANG[famkey(c)].append(c)
def _j2(n): return json.load(open(os.path.join(DATA, n + '.json'), encoding='utf-8'))['cards']
NOLORE = re.compile(r'\W*not preserved', re.I)
def wrx(*ws): return re.compile(r"(?<![\w])(?:" + '|'.join(re.escape(w) for w in ws) + r")(?:s|'s|s'|’s|s’)?(?![\w])", re.I)
def own(c, f):
    t = clean(c.get(f)) or (clean(c.get('printed_' + f)) if c.get('language') == 'en' else '')
    return '' if f == 'lore' and NOLORE.match(t) else t
def chars_of(fk): return [c for c in FAM[fk] if c.get('type') == 'Character'] + [c for c in LANG.get(fk, []) if c.get('type', 'Character') == 'Character']
def text(c, f):
    """(text, source page) of a version page: its own, else a page of its set, else the family's first printing with that
    text; a page in another language follows the family's first printing."""
    l = chars_of(famkey(c))
    if not c.get('language') or c['language'] == 'en':
        t = own(c, f)
        if t: return t, c['page']
        for m in l:
            if m is not c and not m.get('language') and m.get('set') == c.get('set') and own(m, f): return own(m, f), m['page']
    for m in l:
        if not m.get('language') and own(m, f): return own(m, f), m['page']
    return '', None
def types(c):
    '''character types by icon: {"Alien", "Rebel", ...}'''
    s = c.get('subtype') or ''
    if not s: s = clean(re.sub(r'<nowiki>|</nowiki>', '', c.get('type_display') or '')) + ' ' + clean(c.get('icons'))
    return {t for t in ('Alien', 'Rebel', 'Imperial', 'Droid', 'Republic', 'Resistance', 'Sith', 'First Order') if re.search(r'\b' + t + r'\b', s)}
def ftypes(c):
    t = types(c)
    if t: return t
    for m in chars_of(famkey(c)):
        if types(m): return types(m)
    return set()
# --- objectives -------------------------------------------------------------
BS, ISB = wrx('Black Sun'), wrx('ISB', 'Rebel', 'Rebellion')
def r_aobs(c, always):
    if 'Black Sun agent' in always: return []
    why = [w for w in ('bounty hunter', 'information broker') if w in always]
    if why: return [('Black Sun agent', why[0])]
    lo, src = text(c, 'lore')
    if 'Alien' in ftypes(c) and BS.search(lo): return [('Black Sun agent', 'alien, lore: ' + sent(lo, BS))]
    return []
def r_isb(c, always):
    lo, src = text(c, 'lore')
    if not ISB.search(lo): return []
    w = 'lore: ' + sent(lo, ISB)
    return [(x, w) for x in ('ISB Agent', 'spy') if x not in always]
def sent(t, rx):
    for s in re.split(r'(?<!\bDr\.)(?<!\bMr\.)(?<=[.!?”"])\s+', t):
        if rx.search(s): return s.strip()
    return t[:120]
OBJ = [('Agents Of Black Sun', 'Agents Of Black Sun / Vengeance Of The Dark Prince', r_aobs),
       ('ISB Operations', "ISB Operations / Empire's Sinister Agents", r_isb)]
def cond(c, always):
    '''[(objective index, [(characteristic, reason)])] for a Dark Side character page'''
    if c.get('side') != 'Dark': return []
    return [(i, g) for i, (_, _, f) in enumerate(OBJ) for g in [f(c, always)] if g]
# --- conditional in the card's own game text: decisions.json "when" {family: label} ------------------------------------
import rulings
from gen import DEC, sentences
WHEN = {(fk, w): lab for w, d in DEC.items() for fk, lab in (d.get('when') or {}).items()}
# --- PC card data per page: that page's own id, else its set, else the family when every id agrees ------------------------
PCJ = {}
for _f in ('Light', 'Dark'):
    for _x in _j2(_f):
        PCJ[_x['gempId']] = _x
GEMP = {c['cardId']: c for c in json.load(open(os.path.join(DATA, 'card_blueprint_database.json'), encoding='utf-8'))}
def cards(c, src):
    '''records of src (PCJ or GEMP) for a version page: own id, else pages of its set, else the whole family'''
    fam = chars_of(famkey(c))
    for grp in ([c], [m for m in fam if m.get('set') == c.get('set')], fam):
        r = [src[g] for m in grp for g in sorted(gids(m)) if g in src]
        if r: return r
    return []
def pcset(c):
    '''characteristics of the PC card data; from the family only what all its records share'''
    r = cards(c, PCJ)
    s = [{x for f in ('front', 'back') for x in ((k.get(f) or {}).get('characteristics') or [])} for k in r]
    return set.intersection(*s) if s else set()
# --- kinds of trooper and guard -------------------------------------------------------------------------------------------
KIND = [('biker scout', 'trooper', r'biker scouts?'), ('clone trooper', 'trooper', r'clone troopers?'), ('Cloud City trooper', 'trooper', r'Cloud City troopers?'),
        ('Death Star trooper', 'trooper', r'Death Star troopers?'), ('death trooper', 'trooper', r'death troopers?'), ('Echo Base trooper', 'trooper', r'Echo Base troopers?'),
        ('Rebel trooper', 'trooper', None), ('sandtrooper', 'trooper', r'sandtroopers?'), ('snowtrooper', 'trooper', r'snowtroopers?'), ('stormtrooper', 'trooper', r'stormtroopers?'),
        ('bodyguard', 'guard', r'bodyguards?'), ('Coruscant Guard', 'guard', r'Coruscant guards?'), ('MagnaGuard', 'guard', r'MagnaGuards?'), ('Royal Guard', 'guard', r'Royal Guards?')]
ALSO_STORM = {'biker scout', 'death trooper', 'sandtrooper', 'snowtrooper'}
KACC = {k: set(v) for k, v in DEC.get('_kinds', {}).get('accept', {}).items()}
KREJ = {k: set(v) for k, v in DEC.get('_kinds', {}).get('reject', {}).items()}
def kinds(c, always):
    '''{"trooper": [...], "guard": [...]}: words of the card (title, lore, own game text), the rulebook's named cards'''
    o = {}
    named = set(rulings.kinds(c)); t = text(c, 'title')[0] if c.get('language') else own(c, 'title')
    gt = [s for s in sentences(text(c, 'game_text')[0]) if len(s.split()) <= 4]
    body = [t, text(c, 'lore')[0]] + gt
    for n, g, rx in KIND:
        if g not in always: continue
        if n == 'Rebel trooper': hit = 'Rebel' in ftypes(c)
        else: hit = n in named or famkey(c) in KACC.get(n, ()) or (famkey(c) not in KREJ.get(n, ()) and any(re.search(r'(?<!\w)' + rx + r"(?:'s|’s|s'|s’)?(?!\w)", b, re.I) for b in body))
        if hit: o.setdefault(g, []).append(n)
    tr = o.get('trooper', [])
    if set(tr) & ALSO_STORM and 'stormtrooper' not in tr: tr.append('stormtrooper')
    return o
# --- droid subtype --------------------------------------------------------------------------------------------------------
def droid(c):
    '''printed droid subtype(s): PC card data extraText (as printed), else swccg-gemp modelTypes, else |model='''
    if 'Droid' not in ftypes(c): return []
    for r in cards(c, PCJ):
        x = [t for f in ('front', 'back') for t in ((r.get(f) or {}).get('extraText') or []) if 'roid' in t or 'Astromech' in t]
        if x: return sorted({y.strip().replace(' Droid', '') for y in re.split(r'\s*&\s*', x[0])})
    for r in cards(c, GEMP):
        if r.get('modelTypes'): return [m.title().replace('_', ' ').replace(' Droid', '') for m in r['modelTypes']]
    for g in sorted(set().union(*[gids(m) for m in chars_of(famkey(c))])):              # another printing of the same card
        if GEMP.get(g, {}).get('modelTypes'): return [m.title().replace('_', ' ').replace(' Droid', '') for m in GEMP[g]['modelTypes']]
    for m in [c] + chars_of(famkey(c)):
        if m.get('model'): return [clean(m['model']).replace(' Droid', '').replace(' droid', '')]
    return []
RUNIT = {'Astromech', 'Vehicle', 'Vehicle Repair'}
# --- gender ---------------------------------------------------------------------------------------------------------------
FDEC = DEC.get('_female', {})
FPER = {'Leia Organa', 'Mara Jade', 'Aurra Sing', 'Padmé Amidala', 'Amidala', 'Lady Valarian'}
def _fem_family(fk):
    l = chars_of(fk)
    if fk in FDEC.get('reject', {}): return ''
    if fk in FDEC.get('both', {}): return 'male and female'
    if fk in FDEC.get('accept', {}): return 'female'
    for c in l:
        if rulings.female(c) or set(rulings.persona(c)) & FPER: return 'female'
        if re.search(r'\bfemales?\b', own(c, 'lore'), re.I): return 'female'
        if any('female' in {x.lower() for x in (PCJ[g]['front'].get('characteristics') or [])} for g in gids(c) if g in PCJ): return 'female'
    return ''
_F = {}
def female(c):
    k = famkey(c)
    if k not in _F: _F[k] = _fem_family(k)
    return _F[k]
# --- other attributes -----------------------------------------------------------------------------------------------------
SKY = {'Leia Organa', 'Luke Skywalker', 'Anakin Skywalker', 'Shmi Skywalker'}
NOSQ = {'BoShek', 'Admiral Raddus'}                                  # Specific Rulings: not Rogue Squadron pilots
def attrs(c):
    '''[(key, wikitext)]'''
    o = []
    t = rulings.short(c); pc = {x.lower() for x in pcset(c)}
    ro = re.search(r'\bRogue Squadron (?:pilot|leader)|\bmember of Rogue Squadron', text(c, 'lore')[0], re.I)
    if ('rogue squadron pilot' in pc or ro) and not any(n in t for n in NOSQ): o.append(('Rogue Squadron pilot', 'Rogue Squadron pilot'))
    if re.search(r'\bOperative$', t): o.append(('operative', '[[Operatives|operative]]'))
    if (c.get('side') == 'Light' and set(rulings.persona(c)) & SKY) or 'Shmi Skywalker' in rulings.persona(c) or t.startswith('Shmi Skywalker') or (c.get('side') == 'Light' and re.search(r'\bBen Solo\b', t)):
        o.append(('Skywalker', '[[Persona|Skywalker]]'))
    for r in cards(c, PCJ)[:1]:
        for x in (r['front'].get('extraText') or []):
            if re.match(r'(Roar|Rhythm|Ter[aä]s K[aä]si|\+ X|Carbon-Frozen)', x): o.append((x, '“' + x + '” <small>(printed under the picture)</small>'))
    return o
