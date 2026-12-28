'''Species pages (swccg-guild/work#1741): same engine as gen.py (Rule Of Three on title, lore, game text), one word per
GEMP Species enum entry. Species words are proper nouns: matched case-sensitively. A lore-only hit counts when GEMP
(setSpecies) or the Players Committee card data (front/back characteristics) gives the card that species; a lore hit
without either is listed for review (usually lore about another card: "Jabba the Hutt's", "hunted Wookiees").'''
import sys, os, json, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen
from gen import *
NAMES = json.load(open(os.path.join(DATA, 'species_names.json')))
NAMES.update({'PAUAN': "Pau'an", 'CHORIN': 'Chorin'})     # printed on cards, not in the GEMP enum
GS = json.load(open(os.path.join(DATA, 'gemp_species.json')))
SDEC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'species_decisions.json'))) if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'species_decisions.json')) else {}
ENUM = {v: k for k, v in NAMES.items()}
def word_rx(w):
    e = re.escape(w).replace("'", "['’]")
    return r"(?-i:\b" + e + r"(?:s|'s|s'|’s|s’)?\b)"
def setup(w):
    d = dict(SDEC.get(w, {})); d.setdefault('rx', word_rx(w)); d.setdefault('gemp', [])
    gen.DEC[w] = d
def support(w, gids):
    g = sorted(x for x in gids if ENUM[w] in GS.get(x, []))
    p = sorted(x for x in gids if x in PJ and w.lower() in PJ[x][1])
    return g, p
def srows(w):
    setup(w)
    rs, review = gen.rows(w)
    keep, rev, dataonly = [], list(review), []
    for r in rs:
        g, p = support(w, r['gids']); r['gemp'], r['pcjson'] = g, p
        fields = {f for f, s, pp in r['evidence']}
        lead = re.compile(r"^(?:(?:Female|Male|Young|Elderly|Old|Ancient|Veteran|Former|Elite|Mighty|Stout|Devious|Cunning|Ruthless|Wily|Shrewd|Clever|Brave|Fearless|Loyal|Proud|Skilled|Notorious|Infamous|Famous|Legendary|Powerful|Wealthy|Large|Small|Huge|Diminutive|Sly) )*" + gen.DEC[w]['rx'])
        selfl = [s for f, s, pp in r['evidence'] if f == 'lore' and lead.match(re.sub(r"''+", '', s)) and len(s.split()) <= 5 and not re.search(r'\b(?:is|are|was|were|has|have|tend|and)\b', s)]
        if fields & {'title', 'game text', 'accepted', 'ruling'} or g or p or selfl:
            if selfl and not (fields & {'title', 'game text', 'accepted', 'ruling'} or g or p): r['note'] = (r.get('note') or '')
            keep.append(r)
        else: rev.append((r['fam'], 'lore mentions the word; neither GEMP nor PC data gives the card this species: ' + '; '.join(s for f, s, pp in r['evidence'])[:300]))
    fams = {r['fam'] for r in keep}
    for fk, l in FAM.items():
        if fk in fams or not any(c.get('type') == 'Character' for c in l): continue
        g, p = support(w, set().union(*[gids(c) for c in l]))
        if g or p: dataonly.append((fk, g, p))
    return keep, rev, dataonly
if __name__ == '__main__':
    tot = collections.Counter()
    for w in sorted(ENUM):
        k, r, d = srows(w)
        print(f'{w}\tkeep {len(k)}\treview {len([x for x in r if x[1].startswith("lore")])}\tdataonly {len(d)}')
