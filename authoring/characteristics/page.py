'''Build a characteristic article (lead, rules, cards that grant it, generated table). swccg-guild/work#1571.
  python3 page.py smuggler > Smuggler.wiki'''
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import *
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
def page(word):
    rs, review = rows(word)
    t = TEXT[word]
    nl = sum(r['side'] == 'Light' for r in rs); nd = len(rs) - nl
    W = word[0].upper() + word[1:]
    out = [t['lead'], '', '== Rules ==', t['rules'], '']
    if t.get('grants'):
        out += ['== Cards that make a character a ' + word + ' ==', t['grants'], '']
    out += [f'== {W}s ==',
            f"<!-- Generated from card data by swccg-wiki authoring/characteristics/ (gen.py {word}; swccg-guild/work#1571). Regenerate rather than edit by hand; add a new card's lore decision to decisions.json. -->",
            f"These {len(rs)} cards ({nl} Light Side, {nd} Dark Side) are {word}s by their own title, lore or game text, under the rule above.<ref name=\"ar2023\" /> "
            "Each line is one card: ''Card'' links its first printing, where its reprints, errata and Virtual remakes are listed under Versions. "
            f"''Set(s)'' lists the first set and each Virtual remake that is a {word}; reprint editions are left out. "
            "Cards are listed by the release date of their first set, then alphabetically. ''Notes'' quotes the words that make the card a " + word + ".",
            table(word, rs), '']
    if t.get('see_also'): out += ['== See also ==', t['see_also'], '']
    out += ['== References ==', '<references />', '', t.get('cats', '[[Category:Characteristics]]')]
    txt = '\n'.join(out)
    for key, full in (('{AR}', AR), ('{GL}', GL), ('{BOLD}', BOLD)):   # first use carries the full ref, later uses the short form
        name = re.search(r'name="([^"]+)"', full).group(1)
        txt = txt.replace(key, full, 1).replace(key, f'<ref name="{name}" />')
    return txt
if __name__ == '__main__':
    print(page(sys.argv[1]))
