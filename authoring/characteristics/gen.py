'''Generate the card table of a characteristic page (e.g. Smuggler) from card data. swccg-guild/work#1571.
  python3 gen.py smuggler            -> prints the table wikitext; writes DATA/gen/<word>.json (rows + cross-check)
Evidence per card (Advanced Rulebook 2023, Appendix D, Rule Of Three): title, lore, or game text that refers to the card
itself ("Smuggler." as a sentence, "is a smuggler"). Lore sentences whose context does not refer to the card are listed
in decisions.json ("reject"), with the reason; game-text mentions of other cards ("your smugglers") never count.
Cross-check: swccg-gemp Keyword enum and the PC card JSON "characteristics" field; disagreements go to the report.'''
import sys, os, json, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import rulings
DEC = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'decisions.json'), encoding='utf-8'))
def cfg(word):
    d = DEC.get(word, {})
    w = re.escape(word)
    pat = d.get('rx') or (r"\b" + w + r"(?:s|'s|s'|’s|s’)?\b")       # per-word override (plurals like spies, thieves; guard/trooper families)
    core = '(?:' + pat + ')'
    g = d.get('gemp', word.upper().replace(' ', '_'))
    return dict(word=word, kw=set([g] if isinstance(g, str) else g),
                rx=re.compile(pat + ''.join('|' + a for a in d.get('also', [])), re.I),
                self_gt=re.compile(r"^(?:" + core + r"|(?:[\w.'’•-]+ ){0,3}(?:is|are) (?:also )?(?:considered )?(?:to be )?(?:a |an )?" + core + r")\.?$|^(?:he|she|it|this character) (?:is|may be treated as) (?:also )?(?:a |an )" + core, re.I),
                other=re.compile(r'\b(?:another|others?)(?: of)?(?: your)?(?: [\w-]+)? ' + core, re.I),    # "your other troopers": he is one himself (Appendix D, Game Text)
                given=d.get('given', {}), reject=d.get('reject', {}), accept=d.get('accept', {}), notes=d.get('notes', {}),
                neg=re.compile('|'.join(d['neg']), re.I) if d.get('neg') else None,
                reject_s=d.get('reject_sentence', {}), max_ability=d.get('max_ability'), types=d.get('types', ['Character']))
def sentences(t): return [s.strip() for s in re.split(r'(?<!\bDr\.)(?<!\bMr\.)(?<!\bSgt\.)(?<=[.!?”"])\s+', t) if s.strip()]
def _plain(s): return re.sub(r"''+", '', s)
def hit(k, s):
    '''the word in s, after blanking phrases that are not the characteristic (e.g. "Clone Wars", "in general")'''
    if k['neg']: s = k['neg'].sub(' ', s)
    return k['rx'].search(s)
def evidence(c, k):
    '''list of (field, sentence) on one page that give it the characteristic; lore sentences keep their printed bold'''
    ev = []
    if k['max_ability']:
        m = re.match(r'\s*(\d+)', c.get('ability') or '')
        if m and int(m.group(1)) > k['max_ability']: return ev     # e.g. Padawan: printed ability 6 or more never counts
    if hit(k, norm(c.get('title'))): ev.append(('title', norm(c.get('title'))))
    for s in sentences(cleanb(c.get('lore'))):
        p = _plain(s)
        if hit(k, p) and not any(x in p for x in k['reject_s'].get(famkey(c), [])): ev.append(('lore', s))
    for s in sentences(clean(c.get('game_text'))):
        if k['self_gt'].search(k['neg'].sub(' ', s) if k['neg'] else s): ev.append(('game text', s))
    if famkey(c) in k['given'] and not ev: ev.append(tuple(k['given'][famkey(c)]))     # words the pattern cannot find (droid subtype, back side)
    if not ev: ev = [('game text', s) for s in sentences(clean(c.get('game_text'))) if k['other'].search(s)][:1]
    if not ev or (ev and famkey(c) in k['reject'] and all(e[0] == 'lore' for e in ev)):
        r = rulings.names(c, k['word'])                             # the rulebook names this card (Specific Rulings)
        if r: ev.append(('ruling', r))
    return ev
def mentions(c, k):
    return any(hit(k, clean(c.get(f))) for f in ('title', 'lore', 'game_text'))
def rows(word):
    k = cfg(word); out = []; review = []
    for fk, l in FAM.items():
        if not any(c.get('type') in k['types'] for c in l): continue
        if fk not in k['given'] and not any(mentions(c, k) or rulings.names(c, word) for c in l): continue
        head = l[0]
        rej = k['reject'].get(fk)
        bys = collections.OrderedDict()
        for c in l:
            if c.get('type') not in k['types']: continue
            ev = evidence(c, k)
            if rej: ev = [e for e in ev if e[0] != 'lore']
            if fk in k['accept'] and not ev and mentions(c, k): ev = [('accepted', k['accept'][fk])]
            bys.setdefault(c.get('set'), []).append((c, ev))
        sets = [s for s, cl in bys.items() if any(ev for _, ev in cl)]
        # a set whose pages carry no lore field inherits the family's lore evidence (errata slips, card lists)
        lore_fam = [e for cl in bys.values() for _, ev in cl for e in ev if e[0] == 'lore']
        for s, cl in bys.items():
            if s in sets: continue
            if lore_fam and not any(c.get('lore') for c, _ in cl) and not any(k['rx'].search(clean(c.get('game_text'))) is None and False for c, _ in cl):
                sets.append(s)
        if not sets:
            review.append((fk, 'mentions only (not the card itself)' if not rej else 'rejected: ' + rej)); continue
        hs = head.get('set')
        sets = [s for s in sets if s == hs or not REPRINT.search(s or '')] or sets[:1]
        sets.sort(key=lambda s: setdate(s))
        evs = collections.OrderedDict()
        for s in sets:
            for c, ev in bys.get(s, []):
                for e in ev: evs.setdefault(e, []).append(c['page'])
        allsets = sorted({c.get('set') for c in l if c.get('type') in k['types'] and (c.get('set') == hs or not REPRINT.search(c.get('set') or ''))}, key=setdate)
        partial = [s for s in allsets if s not in sets]
        g_all = set().union(*[gids(c) for c in l])
        g_yes = sorted(g for g in g_all if g in G and k['kw'] & set(G[g]['kw'] + G[g].get('mod', [])))
        p_yes = sorted(g for g in g_all if g in PJ and word.lower() in PJ[g][1])
        out.append(dict(fam=fk, head=head['page'], title=norm(head.get('title')).replace(' (V)', ''), side=head.get('side'),
                        ctype=head.get('subtype') or head.get('type'), sets=sets, partial=partial,
                        evidence=[(f, s, pp) for (f, s), pp in evs.items()], gemp=g_yes, pcjson=p_yes,
                        gids=sorted(g_all), note=k['notes'].get(fk, '')))
    out.sort(key=lambda r: (setdate(r['sets'][0]), r['title'].lower(), r['side'] != 'Light'))
    return out, review
def note_for(r, word):
    fields = []
    for f, s, pp in r['evidence']:
        if f in fields: continue
        fields.append(f)
    bits = []
    lore = [s for f, s, pp in r['evidence'] if f == 'lore']
    gt = [s for f, s, pp in r['evidence'] if f == 'game text']
    ti = sorted({s for f, s, pp in r['evidence'] if f == 'title'})
    if ti and norm(ti[0]) != r['title']: bits.append('title ' + ' / '.join(f"''{t}''" for t in ti))
    elif ti: bits.append('title')
    if lore: bits.append('lore: “' + lore[0].rstrip() + '”')
    if any(f == 'subtype' for f, s, pp in r['evidence']): bits.append('subtype: “' + next(s for f, s, pp in r['evidence'] if f == 'subtype') + '”')
    if gt: bits.append('game text: “' + gt[0] + '”')
    ru = [s for f, s, pp in r['evidence'] if f == 'ruling']
    if ru and not (ti or lore or gt): bits.append('Advanced Rulebook, ' + rulings.where(ru[0]) + ': “' + ru[0] + '”')
    if r['partial']:
        bits.append('not ' + ', '.join(r['partial']) + ' printing' + ('s' if len(r['partial']) > 1 else ''))
    if r['note']: bits.append(r['note'])
    return '; '.join(bits)
def table(word, rs):
    W = word[0].upper() + word[1:]
    o = ['{| class="wikitable sortable card-characteristic"', '! Card !! Side !! Type !! Set(s) !! Notes']
    for r in rs:
        lab = r['title'] if r['head'] == r['title'] else f"{r['head']}|{r['title']}"
        o += ['|-', f"| [[{lab}]] || [[{r['side']} Side|{r['side']}]] || {r['ctype']} || {' · '.join(setlink(s) for s in r['sets'])} || {note_for(r, word)}"]
    o.append('|}')
    return '\n'.join(o)
if __name__ == '__main__':
    word = sys.argv[1]
    rs, review = rows(word)
    os.makedirs(os.path.join(DATA, 'gen'), exist_ok=True)
    json.dump(dict(rows=rs, review=review), open(os.path.join(DATA, 'gen', word + '.json'), 'w'), indent=1, ensure_ascii=False)
    print(table(word, rs))
    print(len(rs), 'rows', file=sys.stderr)
