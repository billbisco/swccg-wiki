"""Apply the outside-the-deck fixes of swccg-guild/work#1543 to decklist page texts.

Usage: fix1543.py WORKDIR  (WORKDIR holds pages.json {title: {revid, text}} of the 120 pages in title order, cardinfo.json
{page: {title, image}} and dec.tsv: n, cause, evidence, ops). Writes WORKDIR/plan.json. The causes and ops are kept in
evidence-1543/over-limit-causes.tsv. Ops: rm:X / add:X under the Starting Effect; deck:X|Type (move into the deck table);
out:X (deck -> under); other:A=>B / grp:X|Label (other outside groups); relink:A=>B; jp:X (Jabba's Prize group);
siv6 / sivout / sivgeneric (Strong Is Vader's Jedi Tests outside the deck); swap113; deckrm:X; num118."""
import json, re, sys, collections
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__file__), '..'))
import decklist_outside as do

W = sys.argv[1]
pages = json.load(open(W + '/pages.json'))
cinfo = json.load(open(W + '/cardinfo.json'))
keys = sorted(pages)
rows = {int(r[0]): r for r in (l.split('\t') for l in open(W + '/dec.tsv').read().strip().split('\n'))}

# image/label used for a target across the 120 pages
use = collections.defaultdict(collections.Counter)
for v in pages.values():
    for m in re.finditer(r"\{\{CardLink\|([^|}]+)\|([^|}]+)(?:\|label=([^}]+))?\}\}", v['text']):
        use[m.group(1)][(m.group(2), m.group(3) or '')] += 1


def link(t):
    if use[t]:
        img, lab = use[t].most_common(1)[0][0]
    elif cinfo.get(t):
        img, lab = cinfo[t]['image'], (cinfo[t]['title'] if cinfo[t]['title'] != t else '')
    else:
        return f"[[{t}]]"
    return "{{CardLink|%s|%s%s}}" % (t, img, f"|label={lab}" if lab else "")


def tgt(line):
    m = re.search(r"\{\{CardLink\|([^|}]+)|\[\[([^\]|]+)", line)
    return (m.group(1) or m.group(2)).strip() if m else None


SIV = ['Great Warrior', "A Jedi's Strength", 'Domain Of Evil', 'Size Matters Not', 'It Is The Future You See',
       'You Must Confront Vader']
SIVL = 'Used by Strong Is Vader'
ALSO = do.ALSO_LABEL


def edit(n, text):
    ops = [o for o in rows[n][3].split(' ;; ') if o and o != '-']
    if not ops:
        return text, []
    L = text.split('\n')
    h = next(i for i, l in enumerate(L) if do.OUTSIDE_HEADING_RX.match(l))
    e = next(i for i in range(h + 1, len(L)) if L[i].startswith('== '))
    entries, prose = do.parse_outside_block(L[h + 1:e])
    log = []

    def find(t, where='under_se'):
        for x in entries:
            if x.where == where and tgt(x.line) == t:
                return x
        raise KeyError(f'#{n} {t} not under {where}')

    def remove(t, k=1, where='under_se'):
        for _ in range(k):
            x = find(t, where)
            q = do.entry_qty(x.line)
            if q > 1:
                x.line = re.sub(r"^\*\s*\d+x\s+", "* " + (f"{q-1}x " if q > 2 else ""), x.line)
            else:
                entries.remove(x)

    def add_other(label, t):
        entries.append(do.OutsideEntry("* " + link(t), 'other', label, ''))

    deck_adds, deck_rms = [], []
    for op in ops:
        k, _, v = op.partition(':')
        if k == 'rm':
            m = re.fullmatch(r"(.*)x(\d+)", v)
            t, c = (m.group(1), int(m.group(2))) if m and m.group(1).endswith(')') else (v, 1)
            remove(t, c); log.append(f"removed {t}" + (f" x{c}" if c > 1 else ""))
        elif k == 'add':
            entries.append(do.OutsideEntry("* " + link(v), 'under_se')); log.append(f"added {v}")
        elif k == 'deck':
            t, g = v.split('|')
            a, _, b = t.partition('=>')
            remove(a); deck_adds.append((b or a, g)); log.append(f"{b or a}: moved into the deck ({g})")
        elif k == 'deckadd':
            t, g = v.split('|'); deck_adds.append((t, g)); log.append(f"{t}: added to the deck ({g})")
        elif k == 'deckrm':
            deck_rms.append(v); log.append(f"{v}: removed from the deck (struck through on the sheet)")
        elif k == 'out':
            deck_rms.append(v); entries.append(do.OutsideEntry("* " + link(v), 'under_se'))
            log.append(f"{v}: moved from the deck to under the Effect")
        elif k == 'other':
            a, _, b = v.partition('=>')
            remove(a); add_other('', b or a); log.append(f"{b or a}: moved to Also in the player's list")
        elif k == 'grp':
            t, lab = v.split('|'); remove(t); add_other(lab, t); log.append(f"{t}: moved to {lab}")
        elif k == 'relink':
            a, b = v.split('=>')
            x = find(a); x.line = "* " + link(b); log.append(f"relinked {a} -> {b}")
        elif k == 'jp':
            add_other("Jabba's Prize (V)", v); log.append("added Jabba's Prize (kept out by its own text)")
        elif k in ('siv6',):
            have = {tgt(x.line) for x in entries if x.where == 'other'}
            for t in SIV:
                if t not in have:
                    add_other(SIVL, t)
            log.append("Strong Is Vader's six Jedi Tests listed outside")
        elif k in ('sivout', 'swap113', 'num118', 'sivgeneric'):
            deck_rms.append(k)
        else:
            raise ValueError(op)
    # deck table edits
    D = L[:h]
    deck_names = []
    if deck_adds or deck_rms:
        D, dl = deck_edit(n, D, deck_adds, deck_rms, entries, add_other)
        log += dl
    for l in D:
        t = tgt(l) if l.startswith(('*', '#')) else None
        if t:
            deck_names.append(t)
    # keep existing group order (render orders by label already); render
    block = do.render_outside_block(entries, prose, deck_names, 'compact')
    new = D + block + [''] + L[e:] if L[e - 1].strip() == '' else D + block + L[e:]
    return '\n'.join(new), log


def deck_edit(n, D, adds, rms, entries, add_other):
    log = []
    if 'num118' in rms:
        i16 = [i for i, l in enumerate(D) if l.startswith('# ')]
        assert D[i16[15]].strip() == '# &nbsp;', D[i16[15]]
        assert 'CardLink|4-LOM With Concussion Rifle|' in D[i16[24]], D[i16[24]]
        D[i16[15]] = '# ' + link('Oh, Switch Off')
        D[i16[24]] = '# ' + link('Imperial Propaganda (V)')
        for t in ('Oh, Switch Off', 'Imperial Propaganda (V)'):
            x = next(x for x in entries if x.where == 'under_se' and tgt(x.line) == t); entries.remove(x)
        log.append("Oh, Switch Off and Imperial Propaganda (V) moved into the deck list as lines 16 and 25 (the sheet's "
                   "replacements for its struck lines; line 25 had been read as 4-LOM With Concussion Rifle)")
        return D, log
    t = do.find_table_columns(D)
    assert t, n
    blocks = [list(b) for b in t.blocks]

    def head(b):
        m = do.TYPE_HEADER_RX.match(b[0]) if b else None
        return m.group(1) if m else None

    for r in rms:
        if r == 'sivout':
            bi = next(i for i, b in enumerate(blocks) if head(b) == 'Jedi Test')
            cards = [tgt(l) for l in blocks[bi] if l.startswith('*')]
            assert sorted(cards) == sorted(SIV), cards
            del blocks[bi]
            for c in SIV:
                add_other(SIVL, c)
            log.append("the six Jedi Tests moved from the deck to Used by Strong Is Vader")
        elif r == 'sivgeneric':
            gone = 0
            for b in blocks:
                for j in range(len(b) - 1, -1, -1):
                    if b[j].startswith('*') and tgt(b[j]) == 'Jedi Test':
                        del b[j]; gone += 1
            assert gone == 6, gone
            have = {tgt(x.line) for x in entries if x.where == 'other'}
            for c in SIV:
                if c not in have:
                    add_other(SIVL, c)
            log.append("the six unnamed 'Jedi Test #1-6' deck lines replaced by Strong Is Vader's six Jedi Tests outside the deck")
        elif r == 'swap113':
            bi = next(i for i, b in enumerate(blocks) if head(b) == 'Jedi Test')
            assert [tgt(l) for l in blocks[bi] if l.startswith('*')] == ['It Is The Future You See']
            del blocks[bi]
            x = next((x for x in entries if x.where == 'under_se' and tgt(x.line) == 'It Is The Future You See (V) (Virtual Block 2)'), None)
            if x:
                entries.remove(x)
            if not any(x.where == 'other' and tgt(x.line) == 'It Is The Future You See' for x in entries):
                add_other(SIVL, 'It Is The Future You See')
            adds = adds + [('It Is The Future You See (V) (Virtual Block 2)', 'Epic Event')]
            log.append("It Is The Future You See (V) (Epic Event) moved into the deck; Jedi Test #5 moved to Used by Strong Is Vader")
        else:
            found = False
            for b in blocks:
                for j, l in enumerate(b):
                    if l.startswith('*') and tgt(l) == r:
                        del b[j]; found = True; break
                if found:
                    break
            assert found, (n, r)
    for c, g in adds:
        bi = next((i for i, b in enumerate(blocks) if head(b) == g), None)
        line = '* ' + link(c)
        if bi is None:
            nb = [f"'''{g}'''", line]
            pos = next((i for i, b in enumerate(blocks) if (head(b) or '').casefold() > g.casefold()), len(blocks))
            blocks.insert(pos, nb + [''])
        else:
            b = blocks[bi]
            done = False
            for j, l in enumerate(b):
                if l.startswith('*') and tgt(l) == c:
                    q = do.entry_qty(l)
                    b[j] = re.sub(r"^\*\s*(?:\d+x\s+)?", f"* {q+1}x ", l); done = True; break
            if not done:
                j = len(b)
                while j > 1 and not b[j - 1].strip():
                    j -= 1
                b.insert(j, line)
    blocks = [b for b in blocks if any(l.startswith('*') for l in b) or not head(b)]
    # rebuild table columns keeping the cut, then rebalance
    k = min(t.cut, len(blocks))
    def col(bs):
        out = []
        for b in bs:
            out += b
        return out
    D2 = D[:t.start] + col(blocks[:k]) + [D[t.mid]] + col(blocks[k:]) + D[t.end:]
    D2, _ = do.rebalance_table(D2)
    return D2, log


if __name__ == '__main__':
    out = {}
    for n in sorted(rows):
        k = keys[n]
        try:
            new, log = edit(n, pages[k]['text'])
        except Exception as ex:
            print('ERR', n, k, repr(ex)); continue
        out[k] = {'n': n, 'revid': pages[k]['revid'], 'new': new, 'log': log, 'changed': new != pages[k]['text']}
    json.dump(out, open(W + '/plan.json', 'w'))
    print(sum(v['changed'] for v in out.values()), 'changed of', len(out))
