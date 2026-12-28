'''Group pages for starships, vehicles and creatures: new articles and the sections added to existing ones.
  python3 gpages.py <outdir>'''
import sys
from sgroups import *
PDF = 'https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf'
def AR(name, where): return ('ar-' + name, f'[{PDF} Players Committee Advanced Rulebook] (2023), {where}. Preserved copy: [https://web.archive.org/web/20261008192915/{PDF} Internet Archive]. [[Players Committee Advanced Rulebook|Wiki transcription]].')
def GL(name, where): return ('gl20-' + name, f'[[Media:Decipher Glossary 1998.pdf|Star Wars Customizable Card Game Glossary, Version 2.0]], Decipher (November 1998), {where}. Preserved copy: [https://web.archive.org/web/20061215115652id_/http://decipher.com/starwars/rules/pdf/swccgglossary.pdf Internet Archive]. [[Decipher Glossary 2.0|Wiki transcription]].')
def GS(name, where): return ('gs-' + name, f'[[Media:Decipher Glossary Supplement.pdf|Star Wars CCG Glossary Supplement]], Decipher (29 January 2002), {where}. Preserved copy: [https://web.archive.org/web/20041106202626/http://www.decipher.com/starwars/rules/pdf/swccgglossarysupplement.pdf Internet Archive]. [[Decipher Glossary Supplement|Wiki transcription]].')
R = dict([
 AR('rebel', 'Chapter 9, “Starships – Rebel”'), AR('imperial', 'Chapter 9, “Starships – Imperial”'), AR('allegiance', 'Chapter 9, “Starships – Rebel”, “Starships – Imperial” and “Starships – Independent”'),
 AR('resistance', 'Chapter 9, “Starships – Resistance” and “Starships – First Order”'),
 AR('starship-icons', 'Chapter 9, “Starships – Icons”, “Starships – Republic”, “Starships – Trade Federation”, “Starships – Separatist” and “Starships – Clone Army”'),
 AR('names', 'Appendix D, “Identifying Cards”, on cards referred to by name, subtype, or icon'), AR('lore', 'Appendix D, “Lore”'), AR('subtype', 'Chapter 9, “Subtype”'),
 AR('rulings', 'Appendix D, “Specific Rulings”'), AR('bomber', 'Appendix D, “Bomber”'), AR('snub', 'Appendix D, “Snub Fighter”'),
 AR('docking', 'Chapter 9, “Starships – ship-docking capability”'), AR('squadron', 'Chapter 9, “Starships – squadron designations”'),
 AR('squadron-class', 'Chapter 9, “Starships – squadron”'), AR('raddus', 'Specific rulings, “Admiral Raddus”'), AR('persona', 'Appendix D, “Starship Persona Examples”'),
 AR('enclosed', 'Chapter 9, “Starships – Enclosed” and “Vehicles – Enclosed”'), AR('open', 'Chapter 9, “Vehicles – open vehicles”'),
 AR('parasite', 'Chapter 9, “Creatures – Parasites”'), AR('parasite-attack', 'Chapter 6, “Attacks – Parasites Attacking”'), AR('selective', 'Chapter 9, “Creatures – Selective”'),
 GL('rebel', '“Rebel starship” and “independent starships”'), GL('imperial', '“Imperial starship” and “independent starships”'), GL('open', '“open vehicles”'),
 GS('squadron', '“squadron designations”'), GS('bomber', '“bomber”'), GS('docking', '“ship-docking capability” and “movement – unlimited – moving between docked starships”'), GS('enclosed', '“enclosed”'), GS('attaching', '“creature – attaching”')])
def refs(t, inline=False):
    seen = set()
    def f(m):
        k = m.group(1)
        if k in seen: return f'<ref name="{k}" />'
        seen.add(k); return f'<ref name="{k}">{R[k]}</ref>'
    return re.sub(r'\{([a-z0-9]+-[a-z-]+)\}', f, t)
M, SRC = build()
def ctype(c): return re.sub(r'^Combat Vehicle$', 'Combat', sub(c)) + (': ' + cls(c) if cls(c) else '')
def rows(k):
    g = GR[k]; out = []
    for fk, y in M[k].items():
        l = [c for c in SF[fk] if c['type'] in g.types]
        yes = [c for c in l if c['page'] in y]
        if not yes: continue
        head = l[0]; hs = head.get('set')
        s_yes = list(dict.fromkeys(c.get('set') for c in yes)); s_all = list(dict.fromkeys(c.get('set') for c in l))
        keep = lambda s: s == hs or not REPRINT.search(s or '')
        sets = [s for s in s_yes if keep(s)] or s_yes[:1]
        part = [s for s in s_all if s not in s_yes and keep(s)]
        out.append(dict(fam=fk, head=head['page'], title=re.sub(r' \((?:V|Unlimited|Revised)\)$', '', norm(head['title'])), side=head['side'], ctype=ctype(head), sets=sorted(sets, key=setdate), partial=sorted(part, key=setdate),
                        ev=list(dict.fromkeys(y[c['page']] for c in yes))))
    out.sort(key=lambda r: (setdate(r['sets'][0]), r['title'].lower(), r['side'] != 'Light'))
    return out
def note(r, k):
    b = []; seen = set()
    for f, s in r['ev']:
        if f in seen: continue
        seen.add(f)
        if f == 'lore': b.append('lore: “' + s.rstrip() + '”')
        elif f == 'game text': b.append('game text: “' + s + '”')
        elif f in ('title', 'class'): b.append(f)
        elif f == 'icon': b.append('icon')
        elif f == 'no icon': b.append('no allegiance icon')
        elif f == 'ruling': b.append(s)
        elif f == 'capital': b.append('capital starship')
    if r['partial']: b.append('not ' + ', '.join(r['partial']) + (' printings' if len(r['partial']) > 1 else ' printing'))
    return '; '.join(b)
def table(k):
    rs = rows(k); ns = [note(r, k) for r in rs]; nn = any(ns)
    o = ['{| class="wikitable sortable card-group"', '! Card !! Side !! Type !! Set(s)' + (' !! Notes' if nn else '')]
    for r, n in zip(rs, ns):
        lab = r['title'] if r['head'] == r['title'] else f"{r['head']}|{r['title']}"
        o += ['|-', f"| [[{lab}]] || [[{r['side']} Side|{r['side']}]] || {r['ctype']} || {' · '.join(setlink(s) for s in r['sets'])}" + (f' || {n}' if nn else '')]
    return '\n'.join(o + ['|}']), rs
GEN = '<!-- Generated from card data by swccg-wiki authoring/groups/ (gpages.py). Regenerate rather than edit by hand. -->'
def listing(k, what):
    t, rs = table(k); l = sum(r['side'] == 'Light' for r in rs); d = len(rs) - l
    n = f"{len(rs)} card{'s' if len(rs) != 1 else ''} {what[0] if len(rs) == 1 else what[1]}"
    n += ', all Light Side.' if not d and l > 1 else ', all Dark Side.' if not l and d > 1 else '.' if len(rs) == 1 else f': {l} Light Side and {d} Dark Side.'
    return f'{GEN}\n{n}\n{t}'
SETS = "Each line is one card, linked to its first printing. ''Set(s)'' gives its first set and each Virtual remake that belongs here; reprints are left out."
IS = lambda one, many: (f'is {one}', f'are {many}')
CL = "The class is in the box under the picture. A card that names a class, or part of its name, means every starship with those words in that box or in its title.{ar-names}{ar-subtype}"
LORE = "Lore does not count.{ar-lore}"
P_ = collections.OrderedDict()
def page(title, lead, rules, secs, see, cats='[[Category:Card groups]]', hat=''):
    t = (hat + '\n' if hat else '') + lead + '\n\n== Rules ==\n' + '\n'.join('* ' + r for r in rules) + '\n\n' + '\n\n'.join(f'== {h} ==\n{b}' for h, b in secs) + '\n\n== See also ==\n* ' + '[[Card groups]] · ' + ' · '.join(f'[[{s}]]' if not s.startswith('[[') else s for s in see) + '\n\n== References ==\n<references />\n\n' + cats + '\n'
    P_[title] = refs(t)
page('Rebel starship', "A '''Rebel starship''' is a Light Side [[starship]] with no other allegiance icon.{ar-rebel} The card does not print the word: a starship is Rebel because it has no such icon. [[Commander Evram Lajaie]] and [[Commander Vanden Willard]] are two of the cards that help Rebel starships.",
 ['A Light Side starship with the [[Independent Starship|Independent]], [[Republic]], [[Trade Federation]], [[Separatist]], [[Clone Army]] or [[Resistance (icon)|Resistance]] icon is not a Rebel starship.{ar-rebel}{ar-starship-icons}{ar-resistance}',
  "Decipher's Glossary names only the Independent icon.{gl20-rebel}"],
 [('Rebel starships', SETS + '\n' + listing('Rebel starship', IS('a Rebel starship', 'Rebel starships')))], ['Imperial starship', 'Independent Starship', 'Resistance (icon)', 'Rebel', 'Starship'])
page('Imperial starship', "An '''Imperial starship''' is a Dark Side [[starship]] with no other allegiance icon.{ar-imperial} The card does not print the word: a starship is Imperial because it has no such icon. [[Admiral Motti]] deploys -2 “if at least two Imperial starships on table”.",
 ['A Dark Side starship with the [[Independent Starship|Independent]], [[Republic]], [[Trade Federation]], [[Separatist]] or [[First Order]] icon is not an Imperial starship.{ar-imperial}{ar-starship-icons}{ar-resistance}',
  "Decipher's Glossary names only the Independent icon.{gl20-imperial}"],
 [('Imperial starships', SETS + '\n' + listing('Imperial starship', IS('an Imperial starship', 'Imperial starships')))], ['Rebel starship', 'Independent Starship', 'First Order', 'Imperial', 'Starship'])
SQN = dict(Red="[[Red Squadron 7]] helps “your other Red Squadron starfighters”.", Rogue='[[Commander Luke Skywalker]] adds 1 to the forfeit of “all other Rogue Squadron pilots and gunners at same Hoth site”. [[Rogue One]] is here because the Advanced Rulebook makes a specific exception so that [[Admiral Raddus]], its matching pilot, is not a Rogue Squadron pilot.{ar-raddus}',
 Black="The Advanced Rulebook names [[Vader's Custom TIE]] as a Black Squadron starship.{ar-rulings} [[Death Star Assault Squadron]] contains that starship, [[Black 2]] and [[Black 3]].{ar-persona}", Bravo='[[Ric Olié, Bravo Leader]] looks for “two piloted Bravo Squadron starfighters”.', Saber='[[Saber 4]] can join a battle for free “if TIE is in Saber Squadron”.',
 Scythe='[[Combat Response (V)]] helps unique TIEs “except Scythe Squadron TIEs”.', Phoenix='[[Liberator]] lets Phoenix Squadron pilots deploy -1 aboard.')
SQN['Death'] = '[[Death Squadron Assignment]] looks for a card with “Death Squadron” in lore. The Dark Side card named [[Death Squadron]] is not a starship and is not listed.'
secs = [(n + ' Squadron', (SQN[n] + '\n' if n in SQN else '') + listing(n + ' Squadron', (f'belongs to {n} Squadron', f'belong to {n} Squadron'))) for n in SQ]
page('Squadron designation', "A '''squadron designation''' says which squadron a [[starship]] or [[vehicle]] belongs to, such as Red Squadron, Rogue Squadron or Black Squadron.{ar-squadron}{gs-squadron} It is not the same as a [[squadron]], which is one card showing several starfighters.{ar-squadron-class}",
 ['The designation is in the title, lore or game text. [[Black 4]] is a Black Squadron TIE because of its title.{ar-squadron}{gs-squadron}',
  'The words must be about the card itself.{ar-squadron}',
  'Cards that use a designation also ask for something else, such as being a pilot, a gunner or a TIE.{ar-squadron}{gs-squadron}',
  'A character piloting a starship of a squadron is a pilot of that squadron while piloting it. A permanent pilot never is.{ar-squadron}{gs-squadron}'],
 [('Starships and vehicles by squadron', SETS + " ''Notes'' quotes the words that give the designation. Characters with a designation are not listed.")] + secs, ['Squadron', 'Matching pilot', 'Starship', 'Vehicle'])
page('Bomber', "A '''bomber''' is any starship of the class B-wing or TIE/sa.{gs-bomber}{ar-bomber} [[Proton Bombs]] deploy on a bomber, and [[Bombing Run]] lets bombers move to a site.",
 ['The class in the box under the picture decides. The word “bomber” need not be on the card.{gs-bomber}{ar-bomber}'],
 [('Bombers', SETS + '\n' + listing('bomber', IS('a bomber', 'bombers')))], ['Snub fighter', 'TIE', 'Bombing Run', 'Proton Bombs', 'Starfighter'])
page('Snub fighter', "A '''snub fighter''' is any starship of the class A-wing, B-wing, X-wing, Y-wing or Z-95.{ar-snub} [[Balanced Attack]] rewards having more than one class of them in a battle, and [[Corran Horn In Rogue 9]] is better “while with a snub fighter”.",
 ['The class in the box under the picture decides.{ar-snub}', 'A [[squadron]] counts as several starships of its class, so an X-wing squadron is listed too. It is not a starfighter.{ar-squadron-class}'],
 [('Snub fighters', SETS + '\n' + listing('snub fighter', IS('a snub fighter', 'snub fighters')))], ['Bomber', 'TIE', 'Rebel starship', 'Starfighter', 'Squadron'])
page('Ship-docking capability', "'''Ship-docking capability''' lets two of your starships dock, so that pilots, passengers and cargo can move from one to the other.{gs-docking}{ar-docking}",
 ['The two starships must be at the same system or sector. At least one needs ship-docking capability, and at least one must be piloted.{gs-docking}', 'Docking costs 1 Force. You may then move any number of characters, vehicles or starships across, as far as there is room.{gs-docking}',
  'The game text says “Has ship-docking capability”, or shows it as [Ship-docking].{ar-docking}', 'Under Players Committee rules all [[Capital|capital starships]] have it, whether or not the card says so.{ar-docking}'],
 [('Starships with ship-docking capability', SETS + '\n' + listing('ship-docking capability', ('has it', 'have it')))], ['Capacity', 'Capital', 'Starship', 'Passenger'])
def klass(title, key, lead, extra, plural, see, a='a'):
    page(title, lead, [CL, LORE] + extra, [(plural[0].upper() + plural[1:], SETS + '\n' + listing(key, IS(f'{a} {key}', plural)))], see)
klass('Freighter', 'freighter', "A '''freighter''' is a [[starship]] whose class or title contains the word “freighter”.{ar-subtype} [[Corellian Engineering Corporation]] makes “all your freighters” cheaper and faster, and [[Chewie With Blaster Rifle]] adds 3 to the power of any freighter he pilots.",
 ["The Advanced Rulebook gives two examples: [[Hound's Tooth]] is a Modified Corellian Freighter and the [[Millennium Falcon]] a Modified Light Freighter, so both are freighters.{ar-subtype}"], 'freighters', ['[[Transport (group)|Transport]]', 'Cruiser', 'Starfighter', 'Independent Starship'])
klass('Cruiser', 'cruiser', "A '''cruiser''' is a [[starship]] whose class or title contains the word “cruiser”.{ar-names} [[Wooof (V)]] may deploy with any cruiser using [[Combat Response]]. Many cards ask for one kind only, the Star Cruiser.",
 ["The Advanced Rulebook gives two examples: [[Jabba's Space Cruiser]] is a cruiser by its name, and [[Home One]] by its class.{ar-names}", 'A Star Destroyer is not a cruiser, even if its lore calls it one. The rulebook example is [[Conquest]].{ar-lore}', '“Star Cruiser” in game text means the class Mon Calamari Star Cruiser. [[Mon Calamari]] and [[Heavy Turbolaser Battery]] use it.'], 'cruisers', ['Star Destroyer', 'Corvette', 'Dreadnaught', 'Capital'])
klass('Corvette', 'corvette', "A '''corvette''' is a [[starship]] whose class or title contains the word “corvette”.{ar-names} [[Balanced Attack (V)]] asks for your “corvette, cruiser, and frigate”. Older cards such as [[Quad Laser Cannon]] and [[Corellia]] ask for a Corellian Corvette.",
 [], 'corvettes', ['Cruiser', 'Dreadnaught', 'Capital', 'Rebel starship'])
klass('Dreadnaught', 'dreadnaught', "A '''dreadnaught''' is a [[starship]] whose class or title contains the word “dreadnaught”.{ar-names} [[Thrawn Pincer]] adds to the hyperspeed of “a dreadnaught or Star Destroyer”. [[Aquaris]] is narrower: it makes only “Dreadnaught-class cruisers” deploy +3.",
 [], 'dreadnaughts', ['Star Destroyer', 'Cruiser', 'Corvette', 'Capital'])
klass('Star Destroyer', 'Star Destroyer', "A '''Star Destroyer''' is a [[starship]] whose class or title contains the words “Star Destroyer”.{ar-names} [[Turbolaser Battery]] and [[Ion Cannon]] deploy on any Star Destroyer. [[Kuat Drive Yards]] helps only the Imperial-class ones.",
 ['The rulebook example is [[Conquest]]: a card about capital starships, Star Destroyers or Imperial-class Star Destroyers applies to it.{ar-names}'], 'Star Destroyers', ['Dreadnaught', 'Cruiser', 'Imperial starship', 'Capital'])
klass('TIE', 'TIE', "A '''TIE''' is a [[starship]] whose class or title contains “TIE”, such as a TIE/ln, a TIE Interceptor or a TIE Defender.{ar-names} [[Yavin 4: Massassi War Room]] makes all TIEs on table forfeit -1.",
 ['A TIE [[squadron]] counts as three TIEs.{ar-squadron-class}'], 'TIEs', ['Bomber', 'Squadron', 'Squadron designation', 'Imperial starship', 'Starfighter'])
page('Transport (group)', "A '''transport''' [[starship]] is one whose class or title contains the word “transport”.{ar-names} [[Concussion Missiles]] can deploy on “your bomber, A-wing, freighter or transport”. A [[Transport|transport vehicle]] is a different thing.",
 [CL, LORE, 'The Advanced Rulebook adds that [[Bright Hope]] and [[Luminous]] are Medium Transports.{ar-rulings}'],
 [('Transports', SETS + '\n' + listing('transport', IS('a transport', 'transports'))), ('Medium Transports', '[[Evacuation Control]] and [[The First Transport Is Away!]] ask for a Medium Transport.\n' + listing('Medium Transport', IS('a Medium Transport', 'Medium Transports')))], ['Freighter', 'Transport', 'Capital', 'Starship'], hat='{{Hatnote|For vehicles with the word “Transport” under the picture, see [[Transport]].}}')
page('Enclosed vehicle', "An '''enclosed vehicle''' shelters the characters aboard it, as a starship does. Its lore says “enclosed”.{gs-enclosed}{ar-enclosed} Any other [[vehicle]] is an '''open vehicle'''.{ar-open}{gl20-open}",
 ['Characters aboard an enclosed vehicle are not present at the location. They cannot use their own power, fire character weapons or be targeted by weapons.{gs-enclosed}{ar-enclosed}', 'Their ability, forfeit and game text still work, but only pilots and drivers count toward drawing battle destiny.{gs-enclosed}{ar-enclosed}',
  'Characters aboard an open vehicle are present at the site. They can use their own power and fire weapons, and they can be targeted.{gl20-open}{ar-open}', 'All starships are enclosed.{gs-enclosed}{ar-enclosed}'],
 [('Cards that ask', "[[Kal'Falnl C'ndros]] and [[Kitik Keed'kak]] cannot board enclosed vehicles. [[Finn]] adds 3 to the power of an enclosed vehicle he rides as a passenger. [[Insertion Planning]] targets a character “aboard an open vehicle”."), ('Enclosed vehicles', SETS + ' ' + "''Notes'' quotes the lore.\n" + listing('enclosed', IS('an enclosed vehicle', 'enclosed vehicles')))], ['Vehicle', 'Passenger', 'Vehicle group', 'Combat Vehicle', 'Transport'])
VG = dict(speeder=("[[Commander Luke Skywalker (V)]] can take “a speeder” into hand. Snowspeeders, sandspeeders, landspeeders and speeder bikes are all counted here. Many cards ask for a speeder bike only.", IS('a speeder', 'speeders')), swoop=('[[Accelerate]] helps “your swoop”, and [[Swoop Mercenary]] adds 3 to the landspeed of a swoop he drives.', IS('a swoop', 'swoops')),
 skiff=('[[Weequay Skiff Master]] adds 3 to the power of any skiff he drives. [[Free Ride]] can steal a skiff.', IS('a skiff', 'skiffs')), sandcrawler=('[[Magnetic Suction Tube]] deploys on your sandcrawler.', IS('a sandcrawler', 'sandcrawlers')), bantha=("The Advanced Rulebook counts [[Bantha]], [[Rogue Bantha]] and [[URoRRuR'R'R's Bantha]] as banthas, but not [[WED-9-M1 'Bantha' Droid]], [[Bantha Herd]] or [[Bantha Fodder]].{ar-names}", IS('a bantha', 'banthas')),
 dewback=('[[TD-4445]] deploys -2 aboard a dewback.', IS('a dewback', 'dewbacks')), **{'cloud car': ('[[Local Defense]] can take a cloud car into hand.', IS('a cloud car', 'cloud cars'))})
page('Vehicle group', "Some cards ask for a kind of [[vehicle]] by name, such as a speeder, a swoop or a bantha. A '''vehicle group''' is every vehicle that such a name covers.", ['The name must be in the title or in the box under the picture.{ar-names}{ar-subtype}', LORE, 'A card can be in more than one group, and can also be an [[enclosed vehicle]].'],
 [(k[0].upper() + k[1:] + 's', VG[k][0] + '\n' + listing(k, VG[k][1])) for k in VG], ['Vehicle', 'Enclosed vehicle', 'Creature Vehicle', 'Combat Vehicle', 'Transport'])
page('Parasite', "A '''parasite''' is a [[creature]] that attaches to its prey, the host, instead of eating it.{ar-parasite} [[Tauntaun Bones (V)]] and [[Krayt Dragon Bones (V)]] can deploy a creature “except a parasite”.",
 ['The game text says “Parasite:” and then what it attacks.{ar-parasite-attack}', "Decipher's rules call them attaching creatures. The first printings of the Mynock, Vine Snake and Bog-wing do not use the word “parasite”, but the Advanced Rulebook names all three as parasites.{gs-attaching}{ar-parasite}", 'An attached parasite moves with its host and takes up no capacity.{ar-parasite}', 'If the host is lost, the parasite is lost too. If the host is eaten, the parasite detaches first.{ar-parasite}', 'A [[Nudj]] or [[Sleen]] whose text says “Parasite: None.” is not a parasite.'],
 [('Parasites', SETS + '\n' + listing('parasite', IS('a parasite', 'parasites')))], ['Creature', 'Selective Creature', 'Attack'])
X_ = collections.OrderedDict()
def ext(title, after, head, intro, key, what): X_[title] = dict(after=after, text=f'== {head} ==\n{intro} {SETS}\n' + listing(key, what))
ICN = lambda n: (f'has the {n} icon', f'have the {n} icon')
ext('Independent Starship', 'before "See also"', 'Independent starships', 'These starships have the icon.', 'Independent', ICN('Independent'))
for n, t, kinds in (('Republic', 'Republic', 'starships'), ('Trade Federation', 'Trade Federation', 'starships'), ('Separatist', 'Separatist', 'starships and vehicles'), ('Clone Army', 'Clone Army', 'starships and vehicles'), ('Resistance', 'Resistance (icon)', 'starships'), ('First Order', 'First Order', 'starships and vehicles')):
    ext(t, 'before "See also"', f'{n} {kinds}', f'These {kinds} have the {n} icon.', n, ICN(n))
ext('Selective Creature', 'before "See also"', 'Selective creatures', 'These creatures have the icon, or their game text makes them selective.', 'selective', IS('a selective creature', 'selective creatures'))
ext('Creature', 'before "See also"', 'Wampas', 'Some cards ask for a wampa, such as [[Hoth: Wampa Cave (7th Marker)]] and [[Momaw Nadon]]. The Advanced Rulebook adds that [[One-Arm]] is a wampa.{ar-rulings}', 'wampa', IS('a wampa', 'wampas'))
if __name__ == '__main__':
    od = sys.argv[1]; os.makedirs(od + '/pages', exist_ok=True); os.makedirs(od + '/sections', exist_ok=True)
    fn = lambda t: re.sub(r'[/:]', '_', t) + '.wiki'
    for t, x in P_.items(): open(f'{od}/pages/{fn(t)}', 'w').write(x)
    for t, x in X_.items(): open(f'{od}/sections/{fn(t)}', 'w').write(refs(x['text']) + '\n')
    json.dump({'pages': {t: fn(t) for t in P_}, 'sections': {t: dict(file=fn(t), where=x['after']) for t, x in X_.items()}}, open(od + '/plan.json', 'w'), indent=1)
    for t, x in list(P_.items()) + [(k, v['text']) for k, v in X_.items()]: print(t, len(x), x.count('\n|-'))
