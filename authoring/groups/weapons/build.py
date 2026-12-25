'''Build the weapon and device group pages, hub, Talk draft and infobox data.  python3 build.py [outdir, default ./out]'''
import sys, os, json, re, collections
import groups as g
from groups import G_, WD, FOR, setlink, setdate, norm, REPRINT, FAM, P
from refs import subst
from gcross import run as xrun
GAUTH = 'swccg-wiki authoring/groups/'
A = lambda w: ('an ' if w[0] in 'aeiouAEIOU' else 'a ') + w
SW = "''[[Star Wars CCG]]''"
# key: (hatnote, lead, [rule bullets], [cards that name the group])
T = {
'blaster': ('{{Hatnote|For the card, see [[Blaster]].}}', f"A '''blaster''' is a kind of [[weapon]] in {SW}. A card that names a blaster, such as “your blasters”, means every weapon in this group, not only the card titled [[Blaster]].{{GS}}{{AR}}",
  ['Every [[Blaster rifle (group)|blaster rifle]] is a blaster too, because the word is part of its name. So is a blaster pistol, a blaster carbine and a blaster cannon.{AR}',
   'A [[Laser cannon|laser cannon]], a [[Bowcaster (group)|bowcaster]] or an ion gun is not a blaster unless the card uses the word for itself.'],
  ['Blaster Proficiency', 'Blaster Deflection', 'Quick Draw', 'Pinned Down']),
'blaster rifle': ('{{Hatnote|For the cards, see [[Blaster Rifle]] and [[Blaster Rifle (Dark)]].}}', f"A '''blaster rifle''' is a kind of [[weapon]] in {SW}. It counts as three things: a blaster rifle, a [[Blaster (group)|blaster]] and a [[Rifle|rifle]].{{GS}}{{AR}}",
  ["Decipher's Glossary names [[Assault Rifle]] and [[Light Repeating Blaster Rifle]] as weapons that are blaster rifles; for Assault Rifle the words are in its lore.{GL_SCOPE}",
   "[[4-LOM's Concussion Rifle]] is a rifle but not a blaster rifle: its lore only compares it with one. A [[Blaster Scope]] may still deploy on it, because its game text says so.{GL_SCOPE}"],
  ['Portable Fusion Generator', 'An Entire Legion Of My Best Troops', 'Rebel Trooper (V)', 'Stormtrooper (V)']),
'rifle': ('', f"A '''rifle''' is a kind of [[weapon]] in {SW}. Every [[Blaster rifle (group)|blaster rifle]] is a rifle, and so are hunting rifles, stun rifles and other weapons with the word in their name.{{GS}}{{AR}}",
  ['Not every rifle is a [[Blaster (group)|blaster]]. Cards that mean both say “blaster or rifle”.{AR}'],
  ['Gall', 'Jodo Kast', 'Corporal Midge', 'Sabine Wren']),
'lightsaber': ('', f"A '''lightsaber''' is a kind of [[weapon]] in {SW}. It is swung rather than shot, but swinging it counts as firing it.{{GS}}{{GL_SABER}}",
  ['A lightsaber is not present at a system or sector, so it cannot add to a Force drain there.{GL_SABER}{AR_SABER}',
   'Adding to a [[Force drain]] with a lightsaber counts as using it under the 2023 rules, when the bonus is optional.{AR_SABER}'],
  ['Lightsaber Proficiency', 'Blaster Deflection', 'Under Attack']),
'cannon': ('', f"A '''cannon''' is a kind of [[weapon]] in {SW}. [[Laser cannon|Laser cannons]] and [[Ion cannon (group)|ion cannons]] are cannons, and so is any other weapon with the word in its name.{{GS}}{{AR}}",
  ['“Starship cannon” means a cannon that is a [[Starship Weapon|starship weapon]]. An [[AT-AT Cannon]] is a cannon but not a starship cannon.',
   'A blaster cannon is both a cannon and a [[Blaster (group)|blaster]].{AR}'],
  ['TIE Defender Mark I', 'Onyx 1', 'Sentinel-Class Landing Craft', 'Saber 3']),
'laser cannon': ('', f"A '''laser cannon''' is a kind of [[weapon]] in {SW}. Every laser cannon is also a [[Cannon|cannon]].{{GS}}{{AR}}",
  ['[[Nebulon-B Frigate]] takes a laser cannon only if that weapon can deploy on a capital starship by its own game text.{GS_NEB}'],
  ['Nebulon-B Frigate']),
'ion cannon': ('{{Hatnote|For the card, see [[Ion Cannon]].}}', f"An '''ion cannon''' is a kind of [[weapon]] in {SW}. A card that names an ion cannon means every weapon in this group, not only the card titled [[Ion Cannon]].{{GL_ION}}",
  ['Every ion cannon is also a [[Cannon|cannon]].{AR}',
   'Ion cannons are ion weapons: they do not “hit”. A successful shot resets the target at once, for example to armor or maneuver 0 and hyperspeed 0.{AR_ION}',
   '[[Jawa Ion Gun]] is an ion weapon by name, but not an ion cannon.'],
  ['I Want That Ship', 'B-wing Bomber', 'Gray Squadron 1']),
'turbolaser battery': ('{{Hatnote|For the card, see [[Turbolaser Battery]].}}', f"A '''turbolaser battery''' is a kind of [[weapon]] in {SW}: [[Turbolaser Battery]] and [[Heavy Turbolaser Battery]].{{GS}}",
  ['A card that names a turbolaser battery, such as “Turbolaser batteries may deploy and fire free aboard”, covers the heavy ones too, because the words are part of their name.{AR}'],
  ['Thunderflare', 'Nebulon-B Frigate', 'Rendili StarDrive']),
'superlaser': ('{{Hatnote|For the card, see [[Superlaser]].}}', f"A '''superlaser''' is the main weapon of a Death Star in {SW}: [[Superlaser]] or [[Superlaser Mark II]]. Cards that say “a superlaser” or “non-superlaser weapon” mean both.{{AR}}",
  ['Both are [[Long-range weapon|long-range weapons]].{AR_LONG}', 'A superlaser is not a [[Cannon|cannon]]: neither card uses that word.'],
  ['Jedha', 'Galen Erso', 'Sabotage (V)']),
'missile': ('', f"A '''missile''' is a kind of [[weapon]] in {SW}.{{GS}}",
  ['[[Proton torpedoes (group)|Proton torpedoes]] and [[Proton Bombs]] are not missiles.{GS}{AR}'],
  ['Masanya', "That Thing's Operational", 'Captain Jonus In Scimitar 2']),
'proton torpedoes': ('{{Hatnote|For the card, see [[Proton Torpedoes]].}}', f"'''Proton torpedoes''' are a kind of [[weapon]] in {SW}: [[Proton Torpedoes]] and [[Enhanced Proton Torpedoes]].{{GS}}",
  ['A card that lets proton torpedoes deploy or fire free covers the enhanced ones too, because the words are part of their name.{AR}'],
  ['Attack Run', 'Gold 3', 'Red 7', 'Take This!']),
'bowcaster': ('{{Hatnote|For the card, see [[Bowcaster]].}}', f"A '''bowcaster''' is a kind of [[weapon]] in {SW}, made by Wookiees: [[Bowcaster]] or [[Chewbacca's Bowcaster]]. A card that says “a bowcaster” means both.{{AR}}",
  ['A bowcaster is not a [[Blaster (group)|blaster]]. The lore of [[Bowcaster]] only says that its ammunition looks like blaster bolts.'],
  ['Grakchawwaa', 'Life Day']),
'electropole': ('{{Hatnote|For the card, see [[Electropole]].}}', f"An '''electropole''' is a kind of [[weapon]] in {SW}, used by Gungans. A card that says “an electropole” means every weapon with the word in its name.{{AR}}",
  [], ['Gungan Warrior', 'Senator Jar Jar Binks']),
'Ewok weapon': ('', f"An '''Ewok weapon''' is a kind of [[weapon]] in {SW}: one with the word Ewok in its title, or whose game text says it is an Ewok weapon.{{AR}}",
  ['[[Rock]] is an Ewok weapon because its game text begins “Ewok weapon.”'],
  ['Overload', 'Endor: Ewok Village', 'Lumat', 'Life Day']),
'Jawa weapon': ('', f"A '''Jawa weapon''' is a kind of [[weapon]] in {SW}: one with the word Jawa in its title.{{AR}}",
  [], ['Dune Sea Sabacc', "R'kik D'nec, Hero Of The Dune Sea", 'Iasa, The Traitor Of Jawa Canyon']),
'seeker': ('', f"A '''seeker''' is a special kind of [[Automated Weapon|automated weapon]] in {SW}, shown by the word Seeker in its title. It hunts one kind of target.{{AR_SEEK}}",
  ['A seeker deploys and moves like an undercover spy, but it is not a character.{AR_SEEK}',
   'Its targeting is automatic and can catch a character of either side. If there is a choice, the player who controls the seeker chooses.{AR_SEEK}',
   'Like most automated weapons, a seeker is not fired, so cards that let you fire a weapon do not work with it.{AR_AUTO}'],
  ['Remote', 'Sniper', 'Sorry About The Mess', 'Attark']),
'mine': ('', f"A '''mine''' is a kind of [[Automated Weapon|automated weapon]] in {SW} that “explodes” when a card trips it. [[LIN-V8K (Elleyein-Veeatekay)|LIN-V8K]] and [[LIN-V8M (Elleyein-Veeateemm)|LIN-V8M]] lay them.{{AR_MINE}}",
  ['Your mining droid can lay mines face up at its site, or bury cards face down at an exterior planet site, real mines and duds together. See [[Mining droid rules]].{AR_MINE}{GL_MINE}',
   'The word must mean the weapon. [[Spice Mines Of Kessel]] and other cards about mining are not mines.'],
  ['LIN-V8K (Elleyein-Veeatekay)', 'LIN-V8M (Elleyein-Veeateemm)']),
'repeating weapon': ('', f"A '''repeating weapon''' is a [[weapon]] in {SW} whose game text says it may “fire repeatedly”.{{AR_REP}}",
  ['After each shot you may fire again at once, for as long as you want and can pay. When you stop, you cannot start again.{AR_REP}',
   'If something changes the cost of firing or makes it free, only the first shot is affected.{AR_REP}',
   "The game text decides, not the name. [[Maul's Double-Bladed Lightsaber]] fires twice per battle but is not a repeating weapon.{AR_REP} [[Medium Repeating Blaster Cannon]] is not one either: its game text does not say “repeatedly”."],
  ['Desperate Times', 'Mandalorian Mishap']),
'long-range weapon': ('', f"A '''long-range weapon''' is a [[weapon]] in {SW} that can target something at a different location, for example “at same or adjacent site”.{{AR_LONG}}{{GS_LONG}}",
  ['The target does not have to be present with the weapon, but both must be present at their own locations.{AR_LONG}',
   'In a battle, the target must be taking part in the battle; the card that fires does not have to be.{GS_LONG}',
   'A long-range weapon may be used more than once per turn, but only once per battle.{GS_LONG}',
   '[[Blaster Scope]] and [[Electro-Rangefinder]] can give a weapon more range. That does not put it on this list.'],
  []),
'tractor beam': ('{{Hatnote|For the card, see [[Tractor Beam]].}}', f"A '''tractor beam''' is a kind of [[device]] in {SW} that captures starships: [[Tractor Beam]] or [[Death Star Tractor Beam]]. A card that names a tractor beam means both.{{GL_TB}}",
  ['A tractor beam may be used any number of times per turn, but only once per battle by its own game text.{AR_TB}',
   'It is a device, not a weapon.{AR_TB}'],
  ['I Want That Ship', 'Out Of Commission', 'Flawless Marksmanship']),
'comlink': ('{{Hatnote|For the card, see [[Comlink]].}}', f"A '''comlink''' is a kind of [[device]] in {SW}: one with the word Comlink in its title.{{AR}}", [], ['Outpost']),
}
LOREBUL = "Decipher's rules find the word in a weapon's title, game text or lore, as long as it describes the weapon itself.{GS} The Players Committee's 2023 rulebook uses the title and game text, and no longer the lore of a weapon.{AR} "
def rulebullets(k, rs):
    if k in ('repeating weapon', 'long-range weapon', 'seeker'): return []
    b = LOREBUL if any(r['lore_only'] for r in rs) else "A card is in the group when its title or game text uses the word for the card itself.{AR} "
    n = [r for r in rs if r['lore_only']]
    if n: b += ('Cards in the group by lore alone are marked “lore” in the table: ' if len(n) > 1 else 'One card is in the group by lore alone: ') + ', '.join(f"[[{r['head']}|{r['title']}]]" if r['head'] != r['title'] else f"[[{r['head']}]]" for r in n) + '.'
    return [b.strip()]
def note(r):
    b = []
    for f, ss in r['ev'].items():
        if f == 'title':
            o = [s for s in ss if s != r['title'].replace(' (Dark)', '')]
            b.append('title' if not o or len(ss) == 1 else 'title ' + ' / '.join(f"''{s}''" for s in ss))
        elif f == 'ruling': b.append(ss[0] + '{PCJSON}')
        elif f == 'lore' and 'title' in r['ev']: continue
        else: b.append(f + ': “' + re.sub(r'[“”]', lambda m: {'“': '‘', '”': '’'}[m.group(0)], ss[0]) + '”')
    if r['partial']: b.append('not ' + ', '.join(r['partial']))
    return '; '.join(b)
def lk(p, t): return f'[[{t}]]' if p[0].upper() + p[1:] == t[0].upper() + t[1:] else f'[[{p}|{t}]]'
def table(rs):
    o = ['{| class="wikitable sortable card-group"', '! Card !! Side !! Type !! Set(s) !! Notes']
    for r in rs: o += ['|-', f"| {lk(r['head'], r['title'])} || [[{r['side']} Side|{r['side']}]] || {r['sub']} || {' · '.join(setlink(s) for s in r['sets'])} || {note(r)}"]
    return '\n'.join(o + ['|}'])
PERM = g.perm()
def permrows(k):
    gr = G_[k]
    if not gr['rx'] or gr['type'] != 'Weapon' or k in ('Ewok weapon', 'Jawa weapon', 'mine', 'seeker', 'DH-17 blaster'): return []
    by = collections.OrderedDict()
    for x in PERM:
        if gr['rx'].search(x['name']): by.setdefault(x['fam'], []).append(x)
    o = []
    for fk, xs in by.items():
        pages = [p for x in xs for p in x['pages']]; first = [c for c in FAM[fk] if c['page'] in pages][0]
        ss = sorted({c.get('set') for c in FAM[fk] if c['page'] in pages}, key=setdate)
        ss = [s for s in ss if s == first.get('set') or not REPRINT.search(s or '')]
        names = []
        for x in xs:
            if x['name'].replace("’", "'").lower() not in [n.replace("’", "'").lower() for n in names]: names.append(x['name'])
        o.append(dict(page=first['page'], title=norm(first['title']).replace(' (V)', ''), side=first['side'], type=first['type'], sets=ss, names=names))
    o.sort(key=lambda r: (setdate(r['sets'][0]), r['title'].lower())); return o
def permtable(rs):
    o = ['{| class="wikitable sortable card-group-permanent"', '! Card !! Side !! Type !! Set(s) !! Permanent weapon']
    for r in rs: o += ['|-', f"| {lk(r['page'], r['title'])} || [[{r['side']} Side|{r['side']}]] || {r['type']} || {' · '.join(setlink(s) for s in r['sets'])} || {', '.join(r['names'])}"]
    return '\n'.join(o + ['|}'])
def count(n, l):
    d = n - l
    return f"{n} card{'s' if n != 1 else ''} ({', '.join(x for x in ((f'{l} Light Side' if l else ''), (f'{d} Dark Side' if d else '')) if x)})"
def cards(l):
    return ', '.join(lk(p, re.sub(r' \((?:Elleyein|V\)).*', lambda m: ' (V)' if 'V)' in m.group(0) else '', p)) for p in l[:-1]) + (' and ' if len(l) > 1 else '') + lk(l[-1], re.sub(r' \(Elleyein.*', '', l[-1]))
def check_named():
    '''every card a page names as referring to the group must print the word'''
    bad = []
    for k, v in T.items():
        for p in v[3]:
            gr = G_[k]; rx = gr['rx'] if k not in ('Ewok weapon', 'Jawa weapon') else re.compile(k, re.I)
            t = g.clean(P[p].get('game_text')).replace('non-', '') if p in P else None
            if t is None or not (rx.search(t) if rx else 'repeatedly' in t): bad.append((k, p))
    assert not bad, bad
def page(k, rs):
    gr = G_[k]; hat, lead, bul, named = T[k]; pl = gr['plural']; Pl = pl[0].upper() + pl[1:]
    nl = sum(r['side'] == 'Light' for r in rs); th = 'device' if gr['type'] == 'Device' else 'weapon'
    out = ([hat] if hat else []) + [lead, '', '== Rules ==']
    out += ['* ' + b for b in rulebullets(k, rs) + bul]
    if named: out.append(f"* Cards that name the group include {cards(named)}." if len(named) > 1 else f"* {cards(named)} names the group.")
    pr = permrows(k)
    if pr: out.append(f"* A [[Permanent Weapon|permanent weapon]] built into a character, vehicle or starship belongs to the group its name gives. The card that carries it is not itself {A(k)}.{{AR_PERM}}" if k != 'proton torpedoes' else '')
    if k == 'blaster':
        d = g.rows('DH-17 blaster')[0][0]
        out += ['', '=== DH-17 blaster ===', f"[[Compact Firepower]], [[Scout Mercenary]] and [[Biker Scout Gear]] name a DH-17 blaster. That is {lk(d['head'], d['title'])}, whose lore says “{d['ev']['lore'][0]}”"]
    out += ['', f'== {Pl} ==', f'<!-- Generated from card data by {GAUTH} (build.py). Regenerate rather than edit by hand; add a decision to groups_decisions.json. -->',
            f"{count(len(rs), nl)} {'are' if len(rs) != 1 else 'is'} in this group. Each line is one card: ''Card'' links its first printing, where its reprints, errata and Virtual versions are listed under Versions. "
            f"''Set(s)'' lists the first set and each Virtual version that is in the group; reprint editions are left out. ''Notes'' says what puts the {th} in the group.",
            table(rs), '']
    if pr: out += [f'== Cards with a permanent {k} ==' if k != 'proton torpedoes' else '== Cards with permanent proton torpedoes ==', permtable(pr), '']
    sa = ['* [[Card groups]]', '* [[Weapon]] · [[Permanent Weapon]] · [[Matching weapon]]' if th == 'weapon' else '* [[Device]]']
    out += ['== See also =='] + sa + ['', '== References ==', '<references />', '', '[[Category:Card groups]]']
    return subst('\n'.join(out))
def fname(t): return re.sub(r'[/:]', '_', t) + '.wiki'
def hub(idx, multi):
    def tab(typ):
        o = ['{| class="wikitable sortable"', '! Group !! Cards !! Light !! Dark !! What puts a card in it']
        for k, v in idx.items():
            if v['type'] != typ or '#' in v['page']: continue
            o += ['|-', f"| {lk(v['page'], k)} || {v['cards']} || {v['light']} || {v['dark']} || {v['rule']}"]
        return '\n'.join(o + ['|}'])
    t = [f"A '''group''' in {SW} is a word that other cards or rules use for a kind of card, such as “a blaster”, “any tractor beam” or “your rifles”. One card can be in several groups: a [[Blaster Rifle]] is a [[Blaster (group)|blaster]], a [[Blaster rifle (group)|blaster rifle]] and a [[Rifle|rifle]].{{AR}}{{GS}} Characters are described by [[Characteristic|characteristics]] instead.", '',
         '== Rules ==',
         '* A card is in a group when the word is part of its title or type line, when an icon gives it, or when its game text says so.{AR}',
         "* Under Decipher's rules a weapon's lore counts too, if it describes that weapon. Decipher printed a list of these words: blaster, blaster rifle, cannon, ion cannon, laser cannon, laser cannon battery, lightsaber, missile, proton torpedoes, rifle and turbolaser battery.{GS} The Players Committee's 2023 rulebook no longer uses the lore of a weapon.{AR} The group pages count lore and mark every card that depends on it.",
         '* Capital letters make no difference: “Ion Cannon” and “ion cannon” on a card both mean the whole group.{GL_ION}',
         '* A name that is not a group means the card with that title.{GS}',
         '* A weapon also has a type, printed under its picture: [[Character Weapon|character]], [[Starship Weapon|starship]], [[Vehicle Weapon|vehicle]], [[Artillery Weapon|artillery]], [[Automated Weapon|automated]] or Death Star weapon. See [[Weapon]].', '',
         '== Weapons ==', f'{multi} weapon cards are in two or more of these groups.', tab('Weapon'), '', '== Devices ==', tab('Device'), '', '<!-- SHIPS SECTIONS -->', '',
         '== See also ==', '* [[Characteristic]] · [[Species]]', '* [[Card Type]]', '* [[Weapon]] · [[Device]]', '', '== References ==', '<references />', '', '[[Category:Card groups]]\n[[Category:Rules]]']
    return subst('\n'.join(t))
def rule(k):
    if k == 'repeating weapon': return 'game text says it may fire repeatedly'
    if k == 'long-range weapon': return 'game text lets it target another location'
    if k == 'lightsaber': return 'the word in the title (and [[Darksaber]])'
    if k in ('Ewok weapon', 'Jawa weapon'): return f'“{k.split()[0]}” in the title' + (', or game text' if k[0] == 'E' else '')
    return 'the word in the title' + (' or lore' if any(r['lore_only'] for r in ROWS[k]) else '')
ROWS = {k: g.rows(k)[0] for k in G_}
def infobox():
    d = collections.defaultdict(list); why = {}; out = []
    for k, gr in G_.items():
        for fk, l in WD.items():
            y, n = g.decide(l, FOR.get(fk, []), gr)
            for p, e in y.items(): d[p].append([k, gr['page']]); why[p + '|' + k] = e[0]
            if y: out += [(k, p) for p in n]
    return d, why, out
def talk(x, idx, multi):
    known, n, p, gd, pd = x
    def fam(i): return known.get(i)
    t = ['== How the weapon and device groups are made ==',
         f'The group pages for weapons and devices ([[Card groups]]) are generated from card data by {GAUTH} (<code>groups.py</code>, <code>build.py</code>). The words come from Decipher\'s List Of Characteristics in the [[Decipher Glossary Supplement]] of 29 January 2002, from the [[Players Committee Advanced Rulebook]], and from the game text of every card. A word became a group when a rule names it, or when a card uses it for a kind of weapon and more than one card has it.',
         '* A word in the title or game text counts when it means the card itself.',
         "* A word in the lore counts when it describes that weapon and GEMP or the Players Committee card data treats the weapon that way too. Decipher counts lore; the Players Committee's 2023 rulebook (Appendix D) does not list weapons among the cards whose lore matters. The pages mark the cards that depend on lore.",
         '* Each version page is judged on its own text. Pages without text follow their own set, then the family. Japanese pages follow the first printing.', '',
         '=== Lore decisions ===']
    for k, m in g.DEC['lore'].items():
        for c, v in m.items():
            pg = next((l[0]['page'] for l in WD.values() if g.tl(l[0]) == c), c)
            t.append(f"* {k}: {lk(pg, c)}: {'counted' if v['count'] else 'not counted'}. {v['why'][0].upper() + v['why'][1:]}.")
    t += ['', '=== Other decisions ===',
          '* [[Darksaber]] is listed as a lightsaber although it does not print the word. The Players Committee made the card and its card data calls it a lightsaber; GEMP does too.',
          '* [[Concussion Grenade]] is not listed as a long-range weapon: ' + g.DEC['long_range_not']['Concussion Grenade'] + '.',
          '* [[Proton Bombs]] is listed as a long-range weapon because it targets an interior site from a system.', '',
          '=== Words that did not become groups ===']
    t += [f'* {k[0].upper() + k[1:]}: {v}.' for k, v in g.DEC['dropped'].items()]
    t += ['', '=== Differences from GEMP ===', f'{n} GEMP cards were compared.']
    for (ti, k, w), ids in sorted(gd.items()): t.append(f"* {lk(fam(ids[0]), re.sub('^[•◊]+', '', ti))}, {k}: " + ('GEMP has it; the page does not, because no version uses the word.' if w == 'GEMP only' else 'on the page; GEMP does not have it. ' + ('The word is in the title.' if k in ti.lower() else 'The word is in the lore.')))
    t += ['', '=== Differences from the Players Committee card data ===', f'{p} cards were compared.',
          '* The Players Committee data gives most blaster rifles “blaster rifle” and “rifle” but not “blaster”. The pages list them as blasters: the word is in the name, and a few Virtual cards in the same data do have it, such as [[Blaster Rifle (V)]]. GEMP also treats every blaster rifle as a blaster.']
    for (ti, k, w), ids in sorted(pd.items()):
        if k == 'blaster' and 'Rifle' in ti: continue
        t.append(f"* {lk(fam(ids[0]), re.sub('^[•◊]+', '', ti))}, {k}: " + ('only the Players Committee data has it.' if w == 'PC only' else 'on the page; not in the Players Committee data.'))
    t += ['', '~~~~']
    return '\n'.join(t)
if __name__ == '__main__':
    od = sys.argv[1] if len(sys.argv) > 1 else os.path.join(g.HERE, 'out'); os.makedirs(os.path.join(od, 'pages'), exist_ok=True)
    for f in os.listdir(os.path.join(od, 'pages')): os.remove(os.path.join(od, 'pages', f))
    check_named(); d, why, left = infobox()
    fams = collections.defaultdict(set)
    for k, rs in ROWS.items():
        for r in rs: fams[r['fam']].add(k)
    multi = sum(len(v) >= 2 and WD[f][0]['type'] == 'Weapon' for f, v in fams.items())
    idx = collections.OrderedDict((k, dict(page=G_[k]['page'], type=G_[k]['type'], cards=len(rs), light=sum(r['side'] == 'Light' for r in rs), dark=sum(r['side'] == 'Dark' for r in rs), lore_only=sum(r['lore_only'] for r in rs), permanent=len(permrows(k)), rule=rule(k))) for k, rs in ROWS.items())
    for k in G_:
        if k != 'DH-17 blaster': open(os.path.join(od, 'pages', fname(G_[k]['page'])), 'w', encoding='utf-8').write(page(k, ROWS[k]))
    open(os.path.join(od, 'Card groups.wiki'), 'w', encoding='utf-8').write(hub(idx, multi))
    open(os.path.join(od, 'Category_Card groups.wiki'), 'w', encoding='utf-8').write(f"Pages about '''groups''': the words that cards and rules in {SW} use for a kind of card, such as blaster or tractor beam. The list is at [[Card groups]].\n\n[[Category:Game concepts]]")
    open(os.path.join(od, 'Talk_Card groups_weapons.wiki'), 'w', encoding='utf-8').write(talk(xrun(), idx, multi))
    json.dump(d, open(os.path.join(od, 'groups.json'), 'w'), indent=0, ensure_ascii=False); json.dump(idx, open(os.path.join(od, 'index.json'), 'w'), indent=1, ensure_ascii=False)
    json.dump(dict(why=why, left_out=left, families={f: sorted(v) for f, v in fams.items()}), open(os.path.join(od, 'why.json'), 'w'), indent=0, ensure_ascii=False)
    nw = sum(1 for l in WD.values() if l[0]['type'] == 'Weapon')
    print('pages with groups', len(d), '| max per page', max(map(len, d.values())), '| weapon families', nw, 'with a group', sum(WD[f][0]['type'] == 'Weapon' for f in fams), 'in 2+', multi)
    for k, v in idx.items(): print(f"{k}\t{v['cards']}\tL{v['light']} D{v['dark']}\tlore-only {v['lore_only']}\tpermanent {v['permanent']}")
