# One edit per decklist page: era-version links (2008-2013), plan C (complete numbered list -> grouped table),
# plan A (classic Outside the deck block -> compact v3 + even columns) or plan B (even columns only).
import json, re, sys, os, collections
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import decklist_outside as do
import decklist_outside_migrate as M
import decklist_lint as L
import erascan2 as ES
from planc import convert, label
C = ES.C
IDX = M.CardIndex.load(Path(M.__file__).parent / 'decklist-card-index.json')
TALK = json.load(open('talk-numbered.json')) if os.path.exists('talk-numbered.json') else {}
def era_fix(t, txt):
    info, res = ES.scan_page(t, txt)
    fixes = [r for r in res if r.get('pick')]
    unres = [r for r in res if not r.get('pick')]
    for r in sorted(fixes, key=lambda r: -r['span'][0]):
        new = r['pick']; c = C[new]; s, e = r['span']
        if r['cardlink']:
            m = re.match(r'\{\{CardLink\|([^|}]+)\|([^|}]*)((?:\|[^}]*)?)\}\}', r['raw'])
            rest = m.group(3)
            if 'label=' not in rest and label(new) != new:
                rest = '|label=' + (label(r['dest']) if '(V)' in label(r['dest']) or label(new) == label(r['dest']) else label(new)) + rest
            rep = '{{CardLink|' + new + '|' + (c.get('image') or m.group(2)) + rest + '}}'
        else:
            lab = r['label'] or label(r['dest'])
            rep = '[[' + new + ('|' + lab if lab != new else '') + ']]'
        txt = txt[:s] + rep + txt[e:]
    return txt, fixes, unres
def run(t, txt):
    rep = {'t': t, 'parts': []}
    new, fixes, unres = era_fix(t, txt)
    rep['era_fixes'] = [(r['dest'], r['pick'], r['why']) for r in fixes]
    rep['era_unresolved'] = [(r['dest'], r['label'], r['why']) for r in unres]
    if fixes: rep['parts'].append('era')
    if '=== Reserve Deck ===\n' in new:
        c, why = convert(new, t, C, TALK.get(t, ''))
        if c: new = c; rep['parts'].append('C')
        else: rep['planC_incomplete'] = why
    pg = M.parse_page(new)
    classic = '\n=== Outside the deck ===\n' in '\n' + new
    cb = do.column_balance(pg.lines, pg.rs, pg.re_) if pg.rs >= 0 else None
    unb = bool(cb and cb['unbalanced'])
    if classic or unb:
        r = M.migrate(new, t, IDX, layout='compact' if classic else None, rebalance=True)
        if r.changed:
            new = r.text; rep['parts'].append('A' if classic else 'B'); rep['migrate'] = r.changes
        rep['deck'] = [r.deck_before, r.deck_after]; rep['talk'] = r.talk; rep['flags'] = r.flags
    # work#1527: a relinked line (era version, plan C) takes the heading of its new page's |type=
    import decklist_type_heading as TH
    nt, thc, thn = TH.fix(new, IDX)
    if thc: new = nt; rep['parts'].append('T'); rep['type_heading'] = thc
    if thn: rep['type_heading_notes'] = thn
    rep['changed'] = new != txt
    if rep['changed']:
        before = set(L.lint_decklist(txt, t)); after = L.lint_decklist(new, t)
        rep['lint_after'] = after; rep['lint_new'] = sorted(set(after) - before)
    return new, rep
def summary(rep):
    s = []
    p = rep['parts']
    if 'era' in p: s.append(f"{len(rep['era_fixes'])} Virtual card link(s) to the version in the event's pool")
    if 'C' in p: s.append('completed sheet list shown as the grouped deck table')
    if 'A' in p: s.append('Outside the deck v3 layout and even deck columns')
    if 'B' in p: s.append('even deck columns')
    if 'T' in p: s.append("card type headings follow the linked card pages (work#1527)")
    return 'Decklist: ' + '; '.join(s) + ' (swccg-guild/work#1493)'
if __name__ == '__main__':
    src, od = sys.argv[1], Path(sys.argv[2]); (od / 'new').mkdir(parents=True, exist_ok=True)
    out = open(od / 'report.jsonl', 'w'); cnt = collections.Counter(); names = set()
    for l in open(src):
        p = json.loads(l)
        try:
            new, rep = run(p['t'], p['text'])
        except Exception as e:
            cnt['error'] += 1; out.write(json.dumps({'t': p['t'], 'error': repr(e)}) + '\n'); continue
        rep['rev'] = p['rev']
        if rep['changed']:
            safe = re.sub(r'[^A-Za-z0-9._-]+', '_', p['t'])[:120] + '_' + str(p['rev'])
            assert safe not in names; names.add(safe)
            (od / 'new' / (safe + '.wiki')).write_text(new); rep['file'] = safe + '.wiki'; rep['summary'] = summary(rep)
            cnt['changed'] += 1
            for x in rep['parts']: cnt['part-' + x] += 1
            if rep.get('lint_new'): cnt['lint-new'] += 1
        if 'planC_incomplete' in rep: cnt['C-incomplete'] += 1
        cnt['era-fix-links'] += len(rep['era_fixes']); cnt['era-unresolved-links'] += len(rep['era_unresolved'])
        out.write(json.dumps(rep, ensure_ascii=False) + '\n')
    print(dict(cnt))
