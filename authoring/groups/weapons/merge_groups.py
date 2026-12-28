'''Merge the weapons and ships group data into the infobox bucket templates and the hub page.
  python3 merge_groups.py <outdir> [groups.json ...]     default inputs: weapons/out and ships/out next to this file
Writes tpl_*.wiki (Card group row, Card group/data), bucket_<letter>.wiki, "Card groups.wiki", groups_all.json.'''
import sys, os, json, re, collections
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = 'swccg-wiki <code>authoring/groups/</code>'
N = 8
def bucket(p): return p[0].upper() if p[0].upper() in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' else ('0' if p[0].isdigit() else None)
def uc(s): return s[0].upper() + s[1:]
def row(gs): return '{{Card group row' + ''.join(f'|g{i}={k}' + (f'|t{i}={t}' if t != uc(k) else '') for i, (k, t) in enumerate(gs, 1)) + '}}'
def cell(i): return '[[{{#if:{{{t%d|}}}|{{{t%d}}}|{{ucfirst:{{{g%d}}}}}}}|{{{g%d}}}]]' % (i, i, i, i)
ROW = ('<includeonly>{{#switch:{{{g1|}}}|none|=|#default=<tr><th>[[Card groups|{{#if:{{{g2|}}}|Groups|Group}}]]</th><td>' + cell(1)
       + ''.join('{{#if:{{{g%d|}}}|<br />%s}}' % (i, cell(i)) for i in range(2, N + 1)) + '</td></tr>}}</includeonly><noinclude>\n'
       "Infobox row for [[Template:Card]]: '''Group''' / '''Groups''', the kinds of weapon, device, starship, vehicle or creature a card counts as when another card or a rule names one ([[Card groups]]). "
       f'Parameters: <code>g1</code> to <code>g{N}</code> are the names shown; <code>t1</code> to <code>t{N}</code> are the pages they link to, needed only when the page is not simply the name with a capital first letter. <code>none</code> in <code>g1</code> leaves the row out.\n\n'
       'Template:Card calls it from the article\'s <code>|group=</code> to <code>|group8=</code> fields or, when the article sets none, from [[Template:Card group/data]].\n\n'
       'Example: <code><nowiki>{{Card group row|g1=blaster|t1=Blaster (group)|g2=rifle}}</nowiki></code>\n\n[[Category:Templates]]\n</noinclude>')
CARD = ('{{#switch:{{{group|}}}|none=|={{Card group/data|page={{FULLPAGENAME}}}}|#default={{Card group row|g1={{{group}}}|t1={{{group_page|}}}'
        + ''.join('|g%d={{{group%d|}}}|t%d={{{group%d_page|}}}' % (i, i, i, i) for i in range(2, N + 1)) + '}}}}\n')
def data_tpl(bs):
    let = [b for b in bs if b != '0']; call = lambda x: '{{Card group/data/' + x + '|page={{{page|}}}}}'
    return ('<includeonly>{{#switch:{{padleft:|1|{{{page|}}}}}|' + '|'.join(let) + '=' + call('{{padleft:|1|{{{page|}}}}}')
            + ('|0|1|2|3|4|5|6|7|8|9=' + call('0') if '0' in bs else '') + '|#default=}}</includeonly><noinclude>\n'
            'Picks the group data bucket for a card article by the first letter of its title, so [[Template:Card]] shows the [[Card groups|Group]] row on every version page without a per-page field. Buckets: '
            + ' · '.join(f'[[Template:Card group/data/{b}|{b}]]' for b in bs) + f'. A letter with no bucket shows nothing; add the letter here when you create a new bucket. Each bucket maps card page titles to [[Template:Card group row]].\n\nGenerated from card data by {SRC}; check with <code>lint.py</code>.\n\n[[Category:Templates]]\n</noinclude>')
def btext(b, d):
    g = collections.OrderedDict()
    for p in sorted(d): g.setdefault(d[p], []).append(p)
    o = ['|' + '\n|'.join(x.replace('=', '{{=}}') for x in ps) + '=' + r for r, ps in sorted(g.items(), key=lambda x: x[1][0])]
    return ('<includeonly>{{#switch:{{{page|}}}\n' + '\n'.join(o) + '\n|#default=\n}}</includeonly><noinclude>\nCard groups of the card pages whose title starts with ' + b
            + f', for [[Template:Card group/data]]. Generated from card data by {SRC}; regenerate rather than edit by hand. When a card page is created or moved, add its title here.\n\n[[Category:Templates]]\n</noinclude>')
def merge(files):
    d = {}
    for f in files:
        for p, gs in json.load(open(f, encoding='utf-8')).items():
            if p in d: sys.exit(f'page in two files: {p} ({f})')
            if len(gs) > N: sys.exit(f'more than {N} groups: {p} {gs}')
            d[p] = [tuple(x) for x in gs]
    return d
def buckets(d):
    B, odd = collections.defaultdict(dict), []
    for p, gs in d.items():
        if gs: (B[bucket(p)].__setitem__(p, row(gs)) if bucket(p) else odd.append(p))
    return B, odd
if __name__ == '__main__':
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    W, S = os.path.join(HERE, 'out'), os.path.join(os.path.dirname(HERE), 'ships', 'out')
    files = sys.argv[2:] or [f for f in (os.path.join(W, 'groups.json'), os.path.join(S, 'groups.json')) if os.path.exists(f)]
    d = merge(files); B, odd = buckets(d); bs = [b for b in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0' if b in B]
    w = lambda n, t: open(os.path.join(od, n), 'w', encoding='utf-8').write(t)
    w('tpl_Card group row.wiki', ROW); w('tpl_Card group_data.wiki', data_tpl(bs)); w('Template_Card_line.txt', CARD)
    for b in bs: w(f'bucket_{b}.wiki', btext(b, B[b]))
    json.dump(d, open(os.path.join(od, 'groups_all.json'), 'w'), indent=0, ensure_ascii=False)
    h = open(os.path.join(W, 'Card groups.wiki'), encoding='utf-8').read(); sh = os.path.join(S, 'hub_sections.wiki')
    if os.path.exists(sh): h = h.replace('<!-- SHIPS SECTIONS -->', open(sh, encoding='utf-8').read().strip())
    w('Card groups.wiki', h)
    print('files', len(files), '| pages', len(d), '| buckets', len(bs), '| max groups', max(map(len, d.values())), '| titles without a bucket', odd, '| largest bucket', max(len(btext(b, B[b])) for b in bs))
