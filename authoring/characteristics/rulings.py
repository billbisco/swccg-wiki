'''Cards that the rulebook itself gives a characteristic, species, kind or gender (rulings.json: Advanced Rulebook 2023,
Appendix D, Specific Rulings, p. 177). Used as evidence only where the card's own words do not already give it.
Set NO_RULINGS=1 to build without them (words on the card only).'''
import os, re, json
from common import *
HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, 'rulings.json'), encoding='utf-8'))
PER = json.load(open(os.path.join(HERE, 'personas.json'), encoding='utf-8'))      # page -> personas, from Template:Card persona/data (personas.py)
OFF = bool(os.environ.get('NO_RULINGS'))
def short(c): return re.sub(r'[•#]', '', norm(c.get('title'))).replace(' (V)', '').strip()
def is_t(x, c): t = short(c); return t == x or (x == 'Tarl' and t.endswith(' Tarl'))
def persona(c):
    for m in [c] + FAM.get(famkey(c), []):
        if m['page'] in PER: return PER[m['page']]
    return []
QUOTE = {'Wookiee': 'Chewie (the Wookiee, Chewbacca)', ('Rebel Squad Leader', 'trooper'): 'Rebel Squad Leader is a trooper',
         'Alderaanian': 'All character versions of Leia and Tycho are Alderaanian.', 'Corellian': 'All character versions of Dash, Han, Tarl and Wedge are Corellian.',
         ('Grondorn Muse', 'Corellian'): 'Grondorn Muse is a Corellian.', ('Lieutenant Grond', 'Corellian'): 'Lieutenant Grond is a scout and Corellian.',
         ('Lieutenant Grond', 'scout'): 'Lieutenant Grond is a scout and Corellian.', ('Chewie, Enraged', 'Wookiee'): 'Chewie, Enraged is a Wookiee.',
         ('Chief Chirpa', 'Ewok'): 'Chief Chirpa is an Ewok.', ('General Jar Jar', 'Gungan'): 'General Jar Jar is a Gungan.', ('Rep Been', 'Gungan'): 'Rep Been is a Gungan.',
         ('Jabba Desilijic Tiure', 'Hutt'): 'Jabba Desilijic Tiure is a Hutt.', ("URoRRuR'R'R", 'Tusken Raider'): "URoRRuR'R'R is a Tusken Raider.",
         ('Thok & Thug', 'Gamorrean'): 'Thok & Thug is a Gamorrean and a guard.', ('Thok & Thug', 'guard'): 'Thok & Thug is a Gamorrean and a guard.',
         ('Keder The Black', 'guard'): 'Keder The Black is a Coruscant guard.', ('Ewok Sentry', 'scout'): 'Ewok Sentry is a scout.',
         ('Princess Organa', 'senator'): 'Princess Organa is a senator.', ('Weequay Marksman', 'assassin'): 'Weequay Marksman is an assassin.'}
def names(c, word):
    if OFF or c.get('type', 'Character') != 'Character': return ''
    if set(R['persona'].get(word, [])) & set(persona(c)): return QUOTE[word]
    for x in R['title'].get(word, []):
        if is_t(x, c): return QUOTE.get((x, word)) or (QUOTE[word] if x == 'Tarl' else x + ' is a ' + next(k for k, v in R['kind'].items() if x in v) + '.')
    return ''
WHERE = {'Chewie (the Wookiee, Chewbacca)': 'Character Persona Examples (p. 179)', 'Rebel Squad Leader is a trooper': 'Identifying Cards: Game Text (p. 176)'}
def where(q): return WHERE.get(q, 'Specific Rulings (p. 177)')
def kinds(c): return [] if OFF else [k for k, v in R['kind'].items() if any(is_t(x, c) for x in v)]
def female(c): return any(is_t(x, c) for x in R['female'])
