'''All infobox rows of one character page as a dict; shared by infobox.py, inventory.py and the lint.'''
from extra import *
def level(c):
    a = re.sub(r'<.*', '', c.get('ability') or '').strip(); d = c.get('side') == 'Dark'
    return {'3': 'Force-Attuned', '4': 'Force-Sensitive', '5': 'Force-Sensitive', '6': 'Dark Jedi' if d else 'Jedi Knight', '7': 'Dark Jedi Master' if d else 'Jedi Master'}.get(a, '')
def rowdata(c, species, chars):
    fk = famkey(c)
    when = [(WHEN[(fk, w)], [w]) for w in chars if (fk, w) in WHEN]
    always = [w for w in chars if (fk, w) not in WHEN]
    w = [('With [[' + OBJ[i][1] + '|' + OBJ[i][0] + ']]', [x for x, _ in g]) for i, g in cond(c, always)] + when
    k = kinds(c, always)
    d = droid(c)
    return dict(species=list(species), chars=always, when=w, kinds=k, droid=d, runit=bool(set(d) & RUNIT), gender=female(c), attrs=attrs(c), level=level(c))
