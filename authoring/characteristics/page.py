'''Build a characteristic article (lead, rules, cards that grant it, generated table). swccg-guild/work#1571.
  python3 page.py smuggler > Smuggler.wiki'''
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import *
from plain import plain
AR = ('<ref name="ar2023">[https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf Players Committee Advanced Rulebook] (2023), '
      'Appendix D, Identifying Cards: Game Text (p. 176), Characteristics and the list of characteristics (pp. 177–178), '
      'Characteristics – The Rule Of Three (p. 178). Preserved copy: [https://web.archive.org/web/20261008192915/https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf Internet Archive]. '
      '[[Players Committee Advanced Rulebook|Wiki transcription]].</ref>')
GL = ('<ref name="gl20">[[Media:Decipher Glossary 1998.pdf|Star Wars Customizable Card Game Glossary, Version 2.0]], Decipher (November 1998), '
      'p. 35, “characteristics”. Preserved copy: [https://web.archive.org/web/20061215115652id_/http://decipher.com/starwars/rules/pdf/swccgglossary.pdf Internet Archive]. '
      '[[Decipher Glossary 2.0|Wiki transcription]].</ref>')
BOLD = ('<ref name="ar-bold">[https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf Players Committee Advanced Rulebook] (2023), '
        'Glossary, “Boldface Type” (p. 77). Preserved copy: [https://web.archive.org/web/20261008192915/https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf Internet Archive].</ref>')
TEXT = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pagetext.json'), encoding='utf-8'))
# Extra refs some pages use (same sources as above, other pages): {AR_SPY} {AR_SUB} {AR_BSA} {GL_SPY} {GL_LEADER} {GL_TROOPER}
_ARU = '[https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf Players Committee Advanced Rulebook] (2023), '
_ARP = ' Preserved copy: [https://web.archive.org/web/20261008192915/https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf Internet Archive].</ref>'
_GLU = '[[Media:Decipher Glossary 1998.pdf|Star Wars Customizable Card Game Glossary, Version 2.0]], Decipher (November 1998), '
_GLP = ' Preserved copy: [https://web.archive.org/web/20061215115652id_/http://decipher.com/starwars/rules/pdf/swccgglossary.pdf Internet Archive].</ref>'
EXTRA = {'{AR_SPY}': '<ref name="ar-spy">' + _ARU + 'Appendix D, Defined Attributes & Loaded Keywords, “Spy” (p. 177).' + _ARP,
         '{AR_SUB}': '<ref name="ar-sub">' + _ARU + 'Appendix D, Characteristics – Guards, Padawan, Senator, Species, Trade Federation and Troopers (p. 178).' + _ARP,
         '{AR_BSA}': '<ref name="ar-bsa">' + _ARU + 'Specific Rulings, “Agents Of Black Sun / Vengeance Of The Dark Prince” (p. 136).' + _ARP,
         '{GL_SPY}': '<ref name="gl-spy">' + _GLU + 'p. 121, “spy”.' + _GLP,
         '{GL_LEADER}': '<ref name="gl-leader">' + _GLU + 'p. 35, “characteristics”, and p. 82, “leader”.' + _GLP,
         '{GL_TROOPER}': '<ref name="gl-trooper">' + _GLU + 'p. 132, “trooper”.' + _GLP}
def page(word):
    rs, review = rows(word)
    t = TEXT[word]
    nl = sum(r['side'] == 'Light' for r in rs); nd = len(rs) - nl
    W = word[0].upper() + word[1:]
    pl = t.get('plural', word + 's'); a = t.get('a', ('an ' if word[0].lower() in 'aeiou' else 'a ') + word)
    are = t.get('are', 'are ' + pl)
    out = ([t['hatnote']] if t.get('hatnote') else []) + [t['lead'], '', '== Rules ==', t['rules'], '']
    if t.get('grants'):
        out += ['== Cards that make a character ' + a + ' ==', t['grants'], '']
    out += [f"== {t.get('heading', pl[0].upper() + pl[1:])} ==",
            f"<!-- Generated from card data by swccg-wiki authoring/characteristics/ (gen.py {word}). Regenerate rather than edit by hand; add a new card's lore decision to decisions.json. -->",
            f"These {len(rs)} cards ({nl} Light Side, {nd} Dark Side) {are} by their own title, lore or game text, under the rule above.<ref name=\"ar2023\" /> "
            "Each line is one card: ''Card'' links its first printing, where its reprints, errata and Virtual remakes are listed under Versions. "
            f"''Set(s)'' lists the first set and each Virtual remake that {t.get('is', 'is ' + a)}; reprint editions are left out. "
            "Cards are listed by the release date of their first set, then alphabetically. ''Notes'' quotes the words that make the card " + t.get('make', a) + (", in bold where the card prints them in bold." if t.get('boldnote', True) else "."),
            table(word, rs), '']
    if t.get('after'): out += [t['after'], '']
    if t.get('see_also'): out += ['== See also ==', t['see_also'], '']
    out += ['== References ==', '<references />', '', t.get('cats', '[[Category:Characteristics]]')]
    txt = '\n'.join(out)
    for key, full in [('{AR}', AR), ('{GL}', GL), ('{BOLD}', BOLD)] + list(EXTRA.items()):   # first use carries the full ref, later uses the short form
        name = re.search(r'name="([^"]+)"', full).group(1)
        txt = txt.replace(key, full, 1).replace(key, f'<ref name="{name}" />')
    return plain(word[0].upper() + word[1:], txt)
if __name__ == '__main__':
    print(page(sys.argv[1]))
