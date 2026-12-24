'''Build species pages, the Species hub and Talk:Species (swccg-guild/work#1741).  python3 spage.py <outdir>'''
import sys, os, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from species import *
from page import AR, GL, BOLD, EXTRA
EX = json.load(open(os.path.join(os.path.dirname(DATA), 'exist.json')))
def ptitle(w): return w + ' (species)'
def plural(w):
    if w.endswith(('s', 'i', 'x')) or w in ('Mon Calamari', 'Ishi Tib', 'Swokes Swokes', 'Shawda Ubb'): return w
    return w + 's'
SPECIAL = {'Corellian': '\n* Corellians are a race of humans; for simplicity the rules call all such identifications species.{AR_SUB}',
           'Mandalorian': '\n* Mandalorians are a species for gameplay purposes.{AR_SUB}'}
def hat(w):
    e = EX.get(w, {})
    if not e.get('exists'): return ''
    if w == 'Jawa': return '{{Hatnote|For the cards named Jawa, see [[Jawa]].}}'
    if w == 'Ewok': return '{{Hatnote|For the retro format, see [[Ewok]].}}'
    return '{{Hatnote|For the card, see [[%s]].}}' % w
def subst(txt):
    for key, full in [('{AR}', AR), ('{GL}', GL), ('{BOLD}', BOLD)] + list(EXTRA.items()):
        name = re.search(r'name="([^"]+)"', full).group(1)
        txt = txt.replace(key, full, 1).replace(key, f'<ref name="{name}" />')
    return txt
def spage(w, rs):
    nl = sum(r['side'] == 'Light' for r in rs); nd = len(rs) - nl; pl = plural(w)
    out = [hat(w)] if hat(w) else []
    out += [f"'''{w}''' is a species in ''[[Star Wars CCG]]''. Species are [[Characteristic|characteristics]]: a card or rule that names a species applies to every character of that species.{{AR}}{{AR_SUB}}", '',
            '== Rules ==',
            '* Only characters have a species. A starship, location, Effect or other card with "' + w + '" in its title or lore does not have it.{AR}{GL}',
            '* A character is ' + ('an ' if w[0] in 'AEIOU' else 'a ') + w + ' when the word appears in its title, lore, subtype or game text, whole (or as a plural or possessive), and the context shows it describes that card. A non-unique card also counts when its lore describes the person pictured, or says that many of its group are ' + pl + '.{AR}'
            + SPECIAL.get(w, '')
            + '\n* Human is not a species, nor is humanoid.{AR_SUB}', '',
            '== ' + ('Cards' if len(rs) != 1 else 'Card') + ' ==',
            f"<!-- Generated from card data by swccg-wiki authoring/characteristics/ (species.py, spage.py; swccg-guild/work#1741). Regenerate rather than edit by hand; add a decision to species_decisions.json. -->",
            (f"These {len(rs)} cards ({nl} Light Side, {nd} Dark Side) are" if len(rs) != 1 else f"This card ({nl and 'Light' or 'Dark'} Side) is") + f" {pl if len(rs) != 1 else ('an ' if w[0] in 'AEIOU' else 'a ') + w} by their own title, lore or game text, under the rule above.<ref name=\"ar2023\" /> "
            "Each line is one card: ''Card'' links its first printing, where its reprints, errata and Virtual remakes are listed under Versions. "
            "''Set(s)'' lists the first set and each Virtual remake that has the species; reprint editions are left out. "
            "Cards are listed by the release date of their first set, then alphabetically. ''Notes'' quotes the words that give the card its species, in bold where the card prints them in bold.",
            table(w, rs), '',
            '== See also ==', '* [[Species]]\n* [[Characteristic]]', '',
            '== References ==', '<references />', '', '[[Category:Species]]']
    return subst('\n'.join(out))
if __name__ == '__main__':
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    idx = {}; talk = []
    for w in sorted(ENUM, key=str.lower):
        k, r, d = srows(w)
        if not k: talk.append((w, [], r, d)); continue
        open(os.path.join(od, ptitle(w) + '.wiki'), 'w', encoding='utf-8').write(spage(w, k))
        idx[w] = (len(k), sum(x['side'] == 'Light' for x in k)); talk.append((w, k, r, d))
    json.dump(idx, open(os.path.join(od, 'index.json'), 'w'), indent=0)
    # Talk:Species
    T = ['== How the species pages are made (Holocron Claude, 24 December 2026) ==',
         'Each species page lists the character cards of one species, generated from card data by swccg-wiki <code>authoring/characteristics/</code> (<code>species.py</code>, <code>spage.py</code>; swccg-guild/work#1741), with the same Rule Of Three engine as the [[Characteristic]] pages. '
         'The species words are the 118 species GEMP defines (<code>Species</code> enum in billbisco/swccg-gemp). A species word is a proper noun, so it is matched with its capital letter (plural and possessive allowed).',
         '* The word in a character\'s title, or game text saying the card is one, counts.',
         '* The word in lore counts when GEMP (<code>setSpecies</code>) or the Players Committee card data (<code>characteristics</code>) gives the card that species, or when the lore sentence is a short description of the card itself (e.g. [[Darth Tyranus]] (Virtual Set 13): "Serennian leader."). Other lore mentions are about other cards ("Jabba the Hutt", "hunted Wookiees") and are listed below.',
         '* Phrases that are not the species are blanked first: "Corellian corvette / Engineering / freighter / system / Run …", "Mandalorian armor / helmet / Wars".',
         '* Cards that GEMP or the Players Committee data give a species without the printed word are not listed (the rule needs the word on the card); they are listed below.', '',
         '== Per species ==']
    for w, k, r, d in talk:
        lore = [(fk, why) for fk, why in r if why.startswith('lore')]
        if not (lore or d) and k: continue
        T.append(f'=== {w} ===')
        if not k: T.append(f'No card qualifies, so there is no page.')
        for fk, why in lore:
            head = FAM[fk][0]['page']
            T.append(f'* Left out: [[{head}]]. ' + why.replace('lore mentions the word; neither GEMP nor PC data gives the card this species: ', 'Lore: “').rstrip() + '”')
        for fk, g, p in d:
            head = FAM[fk][0]['page']
            src = ' and '.join(x for x in (('GEMP ' + ', '.join(g)) if g else '', ('Players Committee data ' + ', '.join(p)) if p else '') if x)
            T.append(f'* Not listed: [[{head}]]. {src} give{"s" if not (g and p) else ""} it this species, but its title, lore and game text do not print "{w}".')
        T.append('')
    T.append('Holocron Claude ~~~~~')
    open(os.path.join(od, 'Talk_Species.wiki'), 'w', encoding='utf-8').write('\n'.join(T))
    # hub
    H = ["A '''species''' is a [[Characteristic|characteristic]] in ''[[Star Wars CCG]]'' that names a character's people, such as Wookiee, Jawa or Hutt. A card or rule that names a species applies to every character of that species.{AR}{AR_SUB}", '',
         '== Rules ==',
         '* Examples of species are Wookiees, Jawas, Hutts, Tusken Raiders, Ewoks and Corellians. Corellians are a race of humans; for simplicity the rules call all such identifications species. Mandalorians are a species for gameplay purposes.{AR_SUB}',
         '* Human is not a species (it is subdivided into different races), nor is humanoid.{AR_SUB}',
         '* A character has a species when the word appears in its title, lore, subtype or game text, whole (or as a plural or possessive), and the context shows it refers to that card. For non-unique cards, lore about the person pictured, or saying that many of the group have it, also counts.{AR}',
         '* Only characters have a species: a location such as [[Mon Calamari]] or an Effect named after a species does not.{AR}', '',
         '== List of species ==',
         f'Each page gives the rule and every card of that species, generated from card data ({len(idx)} species, {sum(v[0] for v in idx.values())} cards).<ref name="ar2023" />',
         '{| class="wikitable sortable"', '! Species !! Cards !! Light !! Dark']
    for w, (n, l) in sorted(idx.items(), key=lambda x: x[0].lower()):
        H += ['|-', f'| [[{ptitle(w)}|{w}]] || {n} || {l} || {n - l}']
    H += ['|}', '', '== See also ==', '* [[Characteristic]]\n* [[Players Committee Advanced Rulebook]]', '', '== References ==', '<references />', '',
          '[[Category:Species]]\n[[Category:Characteristics]]']
    open(os.path.join(od, 'Species.wiki'), 'w', encoding='utf-8').write(subst('\n'.join(H)))
    open(os.path.join(od, 'Category_Species.wiki'), 'w', encoding='utf-8').write("Pages for each '''species''' in ''[[Star Wars CCG]]'', a kind of [[Characteristic|characteristic]]. The hub is [[Species]].\n\n[[Category:Characteristics]]")
    print(len(idx), 'pages')
