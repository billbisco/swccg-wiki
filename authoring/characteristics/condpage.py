'''Drafts for live pages whose generated part changed, read from the live text so that wording edited on the wiki stays.
  python3 condpage.py <outdir>
- every characteristic and species page: table and count line replaced when card data gives another table
- Black Sun agent, ISB Agent: a second table of the cards that qualify only while the objective is (or has been) in play
- Gender: the whole page; Droid: the "Droid types" section; Species: the count table'''
import sys, os, re, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import infobox as I, species as S, gen
from infobox import *
from extra import *
from wkq import q
from page import _ARU, _ARP, AR
def live(ts):
    o = {}
    for i in range(0, len(ts), 40):
        for p in q(action='query', prop='revisions', rvprop='content', rvslots='main', titles='|'.join(ts[i:i + 40]))['query']['pages'].values():
            o[p['title']] = p['revisions'][0]['slots']['main']['*'] if 'revisions' in p else None
    return o
MARK = re.compile(r'<!-- Generated from card data by swccg-wiki authoring/characteristics/.*?-->\n', re.S)
TAB = '{| class="wikitable sortable card-characteristic"'
def sides(n, d):
    l = n - d
    if n == 1: return 'one'
    if l and d: return f': {l} Light Side and {d} Dark Side'
    return (', both ' if n == 2 else ', all ') + ('Light' if l else 'Dark') + ' Side'
def recount(line, n, d):
    '''"9 accountants ..." with new numbers; the wording is the page's own'''
    s = sides(n, d)
    line = re.sub(r'^\d+ cards', f'{n} cards', line)
    line = re.sub(r'(?:: \d+ Light Side and \d+ Dark Side|, (?:all|both) (?:Light|Dark) Side)\.', s + '.', line)
    return line
def splice(t, tb, rs, species):
    n, d = len(rs), sum(r['side'] == 'Dark' for r in rs)
    m = MARK.search(t); j = t.index(TAB, m.end()); k = t.index('\n|}', j) + 3
    if species:
        head = re.sub(r'It has \d+ cards(?:: \d+ Light Side and \d+ Dark Side|, (?:all|both) (?:Light|Dark) Side)\.', f'It has {n} cards' + sides(n, d) + '.', t[:m.start()])
        return head + t[m.start():j] + tb + t[k:]
    return t[:m.end()] + recount(t[m.end():j], n, d) + tb + t[k:]
def setsof(fk, pages):
    l = FAM[fk]; hs = l[0].get('set')
    s = {c['set'] for c in l if c['page'] in pages and c.get('set')}
    s = [x for x in s if x == hs or not REPRINT.search(x)] or sorted(s)[:1]
    return sorted(s, key=setdate)
def cond_table(i, word):
    '''cards that have `word` only with objective i'''
    lab = 'With [[' + OBJ[i][1] + '|' + OBJ[i][0] + ']]'; rows_ = []
    for fk, l in FAM.items():
        pg = {c['page'] for c in l if any(x == lab and word in ws for x, ws in DATA_.get(c['page'], {}).get('when', []))}
        if not pg: continue
        c = next(c for c in l if c['page'] in pg)
        why = dict(OBJ[i][2](c, DATA_[c['page']]['chars']))[word]
        why = why if not re.fullmatch(r'bounty hunter|information broker', why) else f'[[{why[0].upper() + why[1:]}|{why}]]'
        m = re.match(r'(alien, )?lore: (.*)', why, re.S)
        if m: why = (m.group(1) or '') + 'lore: “' + m.group(2).strip('“”') + '”'
        always = {c['page'] for c in l if word in DATA_.get(c['page'], {}).get('chars', [])}
        head = l[0]
        rows_.append(dict(head=head['page'], title=norm(head.get('title')).replace(' (V)', ''), side=head.get('side'), ctype=head.get('subtype') or head.get('type'), sets=setsof(fk, pg),
                          note=why + ('; always one in ' + ', '.join(setsof(fk, always)) if always else '')))
    rows_.sort(key=lambda r: (setdate(r['sets'][0]), r['title'].lower()))
    o = [TAB, '! Card !! Type !! Set(s) !! Why']
    for r in rows_:
        lab_ = r['title'] if r['head'] == r['title'] else f"{r['head']}|{r['title']}"
        o += ['|-', f"| [[{lab_}]] || {r['ctype']} || {' · '.join(setlink(s) for s in r['sets'])} || {r['note']}"]
    return '\n'.join(o + ['|}']), rows_
GENNOTE = '<!-- Generated from card data by swccg-wiki authoring/characteristics/ (condpage.py). Regenerate rather than edit by hand. -->\n'
WORDREF = '<ref name="ar-word">' + _ARU + 'Chapter 1, “With X in title/lore/game text” (p. 12).' + _ARP
GENREF = '<ref name="ar-gender">' + _ARU + 'Appendix D, Defined Attributes & Loaded Keywords, “Gender” and “Specific Rulings” (p. 177).' + _ARP
GLREF = ('<ref name="gl-gender">[[Media:Decipher Glossary 1998.pdf|Star Wars Customizable Card Game Glossary, Version 2.0]], Decipher (November 1998), “gender of characters”.'
         ' Preserved copy: [https://web.archive.org/web/20061215115652id_/http://decipher.com/starwars/rules/pdf/swccgglossary.pdf Internet Archive]. [[Decipher Glossary 2.0|Wiki transcription]].</ref>')
FEM = re.compile(r"\b(?:females?|she|her|hers|herself|princess|queen|wife|daughter|sisters?|mother|handmaidens?|lady|\w+woman|prophetess)\b", re.I)
def fem_note(fk):
    l = FAM[fk]
    if any(rulings.female(c) for c in l): return 'Advanced Rulebook, Gender (p. 177)'
    if fk in FDEC.get('both', {}): return 'Advanced Rulebook, Specific Rulings (p. 177): “Owen & Beru Lars is both male and female.”'
    if any('Leia Organa' in rulings.persona(c) for c in l): return 'Advanced Rulebook, Specific Rulings (p. 177): “All character versions of Leia are female.”'
    for rx in (re.compile(r'\bfemales?\b', re.I), re.compile(r'\b(?:she|her|hers|herself)\b', re.I), FEM):
        for f, n in (('lore', 'lore'), ('title', 'title'), ('game_text', 'game text')):
            for c in l:
                if rx.search(own(c, f)): return n if n == 'title' else f'{n}: “{sent(own(c, f), rx)}”'
    return 'Players Committee card data'
def gender():
    rs = []
    for fk, l in FAM.items():
        pg = {c['page'] for c in l if DATA_.get(c['page'], {}).get('gender')}
        if pg: rs.append(dict(head=l[0]['page'], title=norm(l[0].get('title')).replace(' (V)', ''), side=l[0]['side'], ctype=l[0].get('subtype') or l[0]['type'], sets=setsof(fk, pg), note=fem_note(fk)))
    rs.sort(key=lambda r: (setdate(r['sets'][0]), r['title'].lower(), r['side'] != 'Light'))
    d = sum(r['side'] == 'Dark' for r in rs)
    o = ["'''Gender''' in ''[[Star Wars CCG]]'' belongs to characters only, droids included. Some cards look for a female or a male character." + GENREF, '',
         '== Rules ==',
         "* A character is male unless its title, lore or game text says otherwise, with words such as she, her, female or princess.<ref name=\"ar-gender\" /> Decipher's 1998 Glossary also counted the picture." + GLREF,
         '* [[Leesub Sirln]], [[Lyn Me]], [[Rystall]] and [[TC-14]] are female. So is every character version of Leia. [[Owen Lars & •Beru Lars|Owen Lars & Beru Lars]] is both male and female.<ref name="ar-gender" />',
         '* A Virtual card has the same gender as the Decipher card with the same title.<ref name="ar-gender" />',
         '* Gender is not a [[characteristic]]: it is not on the rulebook\'s list.<ref name="ar-gender" />', '',
         '== Female characters ==', GENNOTE.rstrip('\n'),
         f'{len(rs)} cards are female{sides(len(rs), d)}. Card pages show it in the Gender row; every other character is male.',
         TAB, '! Card !! Side !! Type !! Set(s) !! Notes']
    for r in rs:
        lab = r['title'] if r['head'] == r['title'] else f"{r['head']}|{r['title']}"
        o += ['|-', f"| [[{lab}]] || [[{r['side']} Side|{r['side']}]] || {r['ctype']} || {' · '.join(setlink(s) for s in r['sets'])} || {r['note']}"]
    return '\n'.join(o + ['|}', '', '== See also ==', '* [[Characteristic]]\n* [[Species]]\n* [[Character]]', '', '== References ==', '<references />', '', '[[Category:Game concepts]]\n[[Category:Rules]]']), rs
def droids(t):
    n = collections.Counter(); ex = collections.defaultdict(list)
    for fk, l in FAM.items():
        ty = next((DATA_[c['page']]['droid'] for c in l if DATA_.get(c['page'], {}).get('droid')), None)
        for x in ty or []:
            n[x] += 1; h = l[0]; ti = norm(h['title']).replace(' (V)', ''); ex[x].append((setdate(h['set']), f"[[{h['page']}|{ti}]]" if ti != h['page'] else f'[[{ti}]]'))
    o = ['== Droid types ==', 'Cards look for a droid by its subtype, such as “your astromech”. Card pages show it in the Droid type row. An R-unit is any astromech or vehicle droid, and a security patrol droid counts as a security droid.'
         '<ref name="ar-runit">' + _ARU + 'Appendix D, Defined Attributes & Loaded Keywords, “R-unit” and “Specific Rulings” (p. 177).' + _ARP, GENNOTE.rstrip('\n'),
         '{| class="wikitable sortable"', '! Type !! Cards !! R-unit !! First cards']
    for x in sorted(n, key=str.lower): o += ['|-', f"| {x} || {n[x]} || {'yes' if x in RUNIT else ''} || {', '.join(e[1] for e in sorted(ex[x])[:3])}"]
    a = '== Example =='; assert t.count(a) == 1
    return t.replace(a, '\n'.join(o + ['|}', '', a]))
if __name__ == '__main__':
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    DATA_ = json.load(open(sys.argv[2], encoding='utf-8')) if len(sys.argv) > 2 else alldata()[0]
    ttl = {w: target(w) for w in WORDS}; ttl.update({w: w + ' (species)' for w in S.ENUM})
    L = live(list(ttl.values()) + ['Species', 'Droid', 'Gender']); out = {}; cnt = {}
    for w, t in ttl.items():
        sp = w in S.ENUM; rs = S.srows(w)[0] if sp else gen.rows(w)[0]
        if sp and rs: cnt[w] = (len(rs), sum(r['side'] == 'Light' for r in rs))
        if L[t] is None:
            if not rs: continue
            assert sp and len(rs) == 1, w
            m = L['Muun (species)']; r = rs[0]
            m = m.replace('Muun', w); m = re.sub(r'on the (?:Light|Dark) Side\.', f"on the {r['side']} Side.", m, 1)
            j = m.index(TAB); k = m.index('\n|}', j) + 3; out[t] = m[:j] + gen.table(w, rs) + m[k:]; continue
        if not rs: print('no rows', w); continue
        x = L[t]; m = MARK.search(x); j = x.index(TAB, m.end()); k = x.index('\n|}', j) + 3; tb = gen.table(w, rs)
        if x[j:k] != tb: out[t] = splice(x, tb, rs, sp)
    def second(title, i, word, head, intro):
        t = out.get(title) or L[title]; tb, rs = cond_table(i, word); a = '\n== See also =='; assert t.count(a) == 1
        out[title] = t.replace(a, f'\n== {head} ==\n{GENNOTE}' + intro.format(n=len(rs)) + '\n' + tb + '\n' + a); return len(rs)
    n1 = second('Black Sun agent', 0, 'Black Sun agent', 'Black Sun agents only with Agents Of Black Sun',
        '{n} more Dark Side cards are Black Sun agents once [[Agents Of Black Sun / Vengeance Of The Dark Prince]] is or has been in play.<ref name="ar-bsa" /> Without it they are not. Each line gives the reason: the card is a bounty hunter or information broker, or an alien with “Black Sun” in its lore.')
    n2 = second('ISB Agent', 1, 'ISB Agent', 'ISB Agents only with ISB Operations',
        '{n} more Dark Side cards are ISB agents and spies once [[ISB Operations / Empire\'s Sinister Agents]] is or has been in play. Without it they are not ISB agents, and they are spies only if their own text says so. The objective looks for the words “ISB”, “Rebel” or “Rebellion” in lore, whatever the sentence says about them. “Rebels” and “Rebel\'s” count, “rebellious” does not.' + WORDREF)
    out['Gender'], g = gender(); out['Droid'] = droids(L['Droid'])
    h = L['Species']
    for w, (n, l) in cnt.items():
        row_ = f'| [[{w} (species)|{w}]] || {n} || {l} || {n - l}'
        if re.search(re.escape(f'| [[{w} (species)|{w}]] || ') + r'.*', h): h = re.sub(re.escape(f'| [[{w} (species)|{w}]] || ') + r'.*', lambda m: row_, h)
        else:
            nx = next(x for x in sorted(cnt, key=str.lower) if x.lower() > w.lower() and f'| [[{x} (species)|' in h)
            h = h.replace(f'|-\n| [[{nx} (species)|', f'|-\n{row_}\n|-\n| [[{nx} (species)|')
    m = re.search(r'(\d+) species, (\d+) cards', h)
    if m: h = h.replace(m.group(0), f'{len(cnt)} species, {sum(v[0] for v in cnt.values())} cards')
    if h != L['Species']: out['Species'] = h
    for t, x in out.items(): open(os.path.join(od, t.replace('/', '_') + '.wiki'), 'w', encoding='utf-8').write(x)
    print(len(out), 'drafts:', ', '.join(sorted(out))); print('with Agents Of Black Sun', n1, '| with ISB Operations', n2, '| female', len(g))
