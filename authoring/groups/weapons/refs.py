'''References used by the group pages (weapons, devices; the ships pages may import them too). Same sources and Preserved
copies as the live characteristic pages and [[Weapon]].'''
_AR = '[https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf Players Committee Advanced Rulebook] (2023), '
_ARP = ' Preserved copy: [https://web.archive.org/web/20261008192915/https://res.starwarsccg.org/rules/SWCCG_2023_AdvancedRulebook.pdf Internet Archive]. [[Players Committee Advanced Rulebook|Wiki transcription]].</ref>'
_GL = '[http://www.decipher.com/starwars/rules/pdf/swccgglossary.pdf Star Wars Customizable Card Game Glossary, Version 2.0], Decipher (November 1998), '
_GLP = ' Preserved copy: [https://web.archive.org/web/20081221001241/http://www.decipher.com/starwars/rules/pdf/swccgglossary.pdf Internet Archive]. [[Decipher Glossary 2.0|Wiki transcription]].</ref>'
_GS = '[http://www.decipher.com/starwars/rules/pdf/swccgglossarysupplement.pdf Star Wars CCG Glossary Supplement], Decipher (updated 29 January 2002), '
_GSP = ' Preserved copy: [https://web.archive.org/web/20081221001241/http://www.decipher.com/starwars/rules/pdf/swccgglossarysupplement.pdf Internet Archive]. [[Decipher Glossary Supplement|Wiki transcription]].</ref>'
def ar(name, what): return f'<ref name="{name}">' + _AR + what + _ARP
def gl(name, what): return f'<ref name="{name}">' + _GL + what + _GLP
def gs(name, what): return f'<ref name="{name}">' + _GS + what + _GSP
REFS = {
 '{AR}': ar('ar2023', 'Appendix D, Identifying Cards, including “Game Text” (p. 176) and “Lore”.'),
 '{GS}': gs('glsupp', 'entry “characteristics” and the List Of Characteristics.'),
 '{GL}': gl('gl20', 'entry “characteristics”.'),
 '{GL_SCOPE}': gl('gl-scope', 'entry “Blaster Scope”.'),
 '{GL_ION}': gl('gl-ion', 'entries “Ion Cannon” and “ion weapons”.'),
 '{GL_TB}': gl('gl-tb', 'entry “Tractor Beam”.'),
 '{GL_SABER}': gl('gl-saber', 'entry “lightsabers”.'),
 '{GL_MINE}': gl('gl-mine', 'entry “mining droid rules”.'),
 '{GS_NEB}': gs('gs-neb', 'entry “Nebulon-B Frigate”.'),
 '{GS_LONG}': gs('gs-long', 'entry “weapon - long-range weapons”.'),
 '{AR_SABER}': ar('ar-saber', 'Chapter 9, “Weapons – Lightsabers” and “Weapons – Using Weapons”.'),
 '{AR_ION}': ar('ar-ion', 'Chapter 9, “Weapons – Ion Weapons”.'),
 '{AR_SEEK}': ar('ar-seek', 'Chapter 9, “Weapons – Seekers”.'),
 '{AR_AUTO}': ar('ar-auto', 'Chapter 9, “Weapons – Automated”.'),
 '{AR_MINE}': ar('ar-mine', 'Appendix C, “Laying Mines”, “Burying Mines”, “Timer Mines” and “Infantry And Vehicle Mines”.'),
 '{AR_REP}': ar('ar-rep', 'Chapter 9, “Weapons – Repeating Weapons (Fire Repeatedly)”.'),
 '{AR_LONG}': ar('ar-long', 'Chapter 9, “Weapons – Long-Range Weapons”.'),
 '{AR_TB}': ar('ar-tb', 'Chapter 9, “Devices – Tractor Beams”.'),
 '{AR_PERM}': ar('ar-perm', 'Chapter 9, “Weapons – Permanent Weapons”.'),
 '{PCJSON}': '<ref name="pcjson">Players Committee card data: [https://raw.githubusercontent.com/swccgpc/swccg-card-json/d4e661ec735dcb111266fbda98704f2181e1cfab/Dark.json swccg-card-json Dark.json] (commit d4e661ec), Darksaber, “characteristics”. Preserved copy: [https://web.archive.org/web/20261026181124/https://raw.githubusercontent.com/swccgpc/swccg-card-json/d4e661ec735dcb111266fbda98704f2181e1cfab/Dark.json Internet Archive].</ref>'}
import re
def subst(t):
    '''first use of a mark carries the full reference, later uses the short form'''
    for k, full in sorted(REFS.items(), key=lambda x: t.find(x[0]) if x[0] in t else 1e9):
        n = re.search(r'name="([^"]+)"', full).group(1)
        t = t.replace(k, full, 1).replace(k, f'<ref name="{n}" />')
    return t
