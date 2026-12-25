'''Write Template:Card characteristic row, the data index and the Template:Card patch.  python3 gen_tpl.py <live dir> <outdir>
The row template keeps every old parameter (s1-s3, c1-c6, part=covered, list=covered, none), so old data buckets keep working.'''
import sys
A = lambda n: '{{{%s|}}}' % n
def br(first, cell): return '{{#if:%s|<br />}}%s' % (first, cell) if first else cell
def char(i): return '[[{{ucfirst:{{{c%d}}}}}|{{{c%d}}}]]{{#if:%s|&nbsp;<small>({{{n%d}}})</small>}}' % (i, i, A('n%d' % i), i)
def when(i):
    l = ', '.join([]) or '[[{{ucfirst:{{{w%dc1}}}}}|{{{w%dc1}}}]]' % (i, i)
    for j in (2, 3): l += '{{#if:%s|, [[{{ucfirst:{{{w%dc%d}}}}}|{{{w%dc%d}}}]]}}' % (A('w%dc%d' % (i, j)), i, j, i, j)
    return '<small>{{{w%d}}}: %s</small>' % (i, l)
def species():
    o = '{{#switch:{{{s1|}}}|none|=|#default=<tr><th>[[Species]]</th><td>[[{{{s1}}} (species)|{{{s1}}}]]'
    for i in (2, 3): o += '{{#if:%s|<br />[[{{{s%d}}} (species)|{{{s%d}}}]]}}' % (A('s%d' % i), i, i)
    return o + '</td></tr>}}'
def droid():
    return ('{{#if:{{{d1|}}}|<tr><th>[[Droid#Droid types|Droid type]]</th><td>{{{d1}}}{{#if:{{{d2|}}}|<br />{{{d2}}}}}'
            '{{#if:{{{sec|}}}|<br /><small>security droid</small>}}{{#if:{{{r|}}}|<br /><small>[[Droid#Droid types|R-unit]]</small>}}</td></tr>}}')
def chars():
    o = '{{#ifeq:{{{c1|}}}|none||{{#if:{{{c1|}}}{{{w1|}}}|<tr><th>{{#if:{{{c2|}}}{{{w1|}}}|[[Characteristic|Characteristics]]|[[Characteristic]]}}</th><td>'
    o += '{{#if:{{{c1|}}}|' + char(1) + '}}'
    for i in range(2, 7): o += '{{#if:%s|<br />%s}}' % (A('c%d' % i), char(i))
    o += '{{#if:{{{w1|}}}|{{#if:{{{c1|}}}|<br />}}' + when(1) + '}}'
    for i in (2, 3): o += '{{#if:%s|<br />%s}}' % (A('w%d' % i), when(i))
    return o + '</td></tr>}}}}'
def rest():
    o = '{{#if:{{{g|}}}|<tr><th>[[Gender]]</th><td>{{{g}}}</td></tr>}}'
    o += '{{#if:{{{a1|}}}|<tr><th>{{#if:{{{a2|}}}|Attributes|Attribute}}</th><td>{{{a1}}}'
    for i in (2, 3, 4): o += '{{#if:%s|<br />{{{a%d}}}}}' % (A('a%d' % i), i)
    return o + '</td></tr>}}'
DOC = """<noinclude>
Infobox rows for [[Template:Card]] on character pages. Every row is left out when its parameters are empty.
{| class="wikitable"
! Row !! Parameters
|-
| [[Species]] || <code>s1</code> to <code>s3</code>: species names (the page title without " (species)").
|-
| Droid type || <code>d1</code>, <code>d2</code>: the droid subtype printed in the box under the picture. <code>r=1</code> adds R-unit, <code>sec=1</code> adds security droid.
|-
| [[Characteristic]] / Characteristics || <code>c1</code> to <code>c6</code>: characteristics as the [[Characteristic]] page writes them. <code>n1</code> to <code>n6</code>: the specialized kinds of that trooper or guard, shown in brackets.
|-
| the same row, small lines || <code>w1</code> to <code>w3</code>: when the character gains more, for example <code><nowiki>With [[Agents Of Black Sun / Vengeance Of The Dark Prince|Agents Of Black Sun]]</nowiki></code>. <code>w1c1</code> to <code>w1c3</code> (and <code>w2c1</code>, <code>w3c1</code>, ...): the characteristics it gains then. A character with no characteristic of its own shows only these lines.
|-
| [[Gender]] || <code>g</code>: <code>female</code>, or <code>male and female</code>. Every other character is male, so nothing is shown.
|-
| Attribute / Attributes || <code>a1</code> to <code>a4</code>: other things cards look for that are not characteristics, as wikitext.
|}
<code>none</code> in <code>s1</code> or <code>c1</code> leaves that row out. <code>part=covered</code> with <code>list=covered</code> prints 1; it is kept for older data.

Template:Card calls it from the article's <code>|species=</code> / <code>|characteristic=</code> fields or, when the article sets neither, from [[Template:Card characteristic/data]].

Example: <code><nowiki>{{Card characteristic row|c1=bounty hunter|w1=With [[Agents Of Black Sun / Vengeance Of The Dark Prince|Agents Of Black Sun]]|w1c1=Black Sun agent}}</nowiki></code>

[[Category:Templates]]
</noinclude>"""
ROW = '<includeonly>{{#switch:{{{part|}}}|covered={{#ifeq:{{{list|}}}|covered|1}}|#default=' + species() + droid() + chars() + rest() + '}}</includeonly>' + DOC
# --- Template:Card -------------------------------------------------------------------------------------------------------
SUBST = [
 ("Ability row: Force sensitivity follows the ability of a character",
  "{{#if:{{{ability|}}}|<tr><th>[[Ability]]</th><td>{{{ability}}}</td></tr>}}",
  "{{#if:{{{ability|}}}|<tr><th>[[Ability]]</th><td>{{{ability}}}{{#ifeq:{{{type|}}}|Character|{{#switch:{{{ability}}}|3=<nowiki> </nowiki><small>([[Force-attuned]])</small>|4|5=<nowiki> </nowiki><small>([[Force-sensitive]])</small>"
  "|6=<nowiki> </nowiki><small>({{#ifeq:{{{side|}}}|Dark|[[Dark Jedi]]|[[Jedi Knight]]}})</small>|7=<nowiki> </nowiki><small>({{#ifeq:{{{side|}}}|Dark|[[Dark Jedi Master]]|[[Jedi Master]]}})</small>}}}}</td></tr>}}"),
 ("Type row: the droid subtype has its own row on character pages",
  "{{#if:{{{model|}}}|<nowiki> </nowiki>({{{model}}})}}}}</td></tr>",
  "{{#ifeq:{{{type|}}}|Character||{{#if:{{{model|}}}|<nowiki> </nowiki>({{{model}}})}}}}}}</td></tr>"),
 ("Characteristics list in the body: not on character pages",
  "{{#if:{{{characteristics|}}}|{{#if:{{#if:{{{species|}}}{{{characteristic|}}}||{{Card characteristic/data|page={{FULLPAGENAME}}|part=covered}}}}||<nowiki />\n<h2>Characteristics</h2>\n{{{characteristics}}}}}}}",
  "{{#ifeq:{{{type|}}}|Character||{{#if:{{{characteristics|}}}|<nowiki />\n<h2>Characteristics</h2>\n{{{characteristics}}}}}}}"),
]
def patch(t):
    for lab, a, b in SUBST:
        assert t.count(a) == 1, (lab, t.count(a))
        t = t.replace(a, b)
    return t
if __name__ == '__main__':
    live, od = sys.argv[1:3]
    open(od + '/Template_Card_characteristic_row.wiki', 'w', encoding='utf-8').write(ROW)
    t = open(live + '/Template_Card.wiki', encoding='utf-8').read(); n = patch(t)
    open(od + '/Template_Card.wiki', 'w', encoding='utf-8').write(n)
    with open(od + '/Template_Card.changes.txt', 'w', encoding='utf-8') as f:
        for lab, a, b in SUBST: f.write('### ' + lab + '\n--- old\n' + a + '\n+++ new\n' + b + '\n\n')
    d = open(live + '/Template_Card characteristic_data.wiki', encoding='utf-8').read()
    a = 'so [[Template:Card]] shows the [[Species]] and [[Characteristic]] infobox rows on every version page without a per-page field.'
    assert d.count(a) == 1
    d = d.replace(a, 'so [[Template:Card]] shows the species, droid type, [[Characteristic]], [[Gender]] and attribute rows on every version page without a per-page field.')
    open(od + '/Template_Card_characteristic_data.wiki', 'w', encoding='utf-8').write(d)
    print('row template', len(ROW), 'chars; Template:Card', len(t), '->', len(n))
