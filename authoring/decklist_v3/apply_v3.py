# Usage: apply_v3.py plan.tsv [seconds]   (plan columns: title, base revid, file, summary)
# Time-boxed, resumable: skips titles in plan.tsv.done; batch-checks the live revid (skips pages changed since
# the dry run: "SKIP changed"); edits with baserevid, reviews, purges in batches. One wiki_lock slot.
import sys, os, json, time
sys.path.insert(0, os.path.expanduser('~/mnt/.grok/claude-agent/1310-evidence/discord-work'))
import wk
plan = sys.argv[1]; limit = float(sys.argv[2]) if len(sys.argv) > 2 else 150
t0 = time.time(); base_dir = os.path.dirname(os.path.abspath(plan))
done = set(l.split('\t')[0] for l in open(plan + '.done', encoding='utf-8')) if os.path.exists(plan + '.done') else set()
rows = []
for line in open(plan, encoding='utf-8'):
    if line.strip():
        t, b, f, s = line.rstrip('\n').split('\t')
        if t not in done: rows.append((t, b, f, s))
log = open(plan + '.done', 'a', encoding='utf-8'); purge = []; n = 0
for i in range(0, len(rows), 25):
    if time.time() - t0 > limit: break
    chunk = rows[i:i + 25]
    r = wk.call(action='query', prop='revisions', rvprop='ids', titles='|'.join(c[0] for c in chunk))
    norm = {x['from']: x['to'] for x in r['query'].get('normalized', [])}
    cur = {p['title']: (p['revisions'][0]['revid'] if 'revisions' in p else 0) for p in r['query']['pages']}
    for t, b, f, s in chunk:
        if time.time() - t0 > limit: break
        rv = cur.get(norm.get(t, t), 0)
        if not rv or rv != int(b):
            print('SKIP changed', t, rv); log.write(f'{t}\tSKIP\t{rv}\n'); log.flush(); continue
        res = wk.call(True, action='edit', title=t, text=open(os.path.join(base_dir, f), encoding='utf-8').read(),
                      summary=s, bot=1, nocreate=1, baserevid=rv, token=wk.token())
        e = res.get('edit', {})
        if e.get('newrevid'): wk.review(e['newrevid'])
        print(t, e.get('result'), e.get('newrevid') or e.get('nochange'), res.get('error', {}).get('code', ''))
        log.write(f"{t}\t{e.get('result') or res.get('error', {}).get('code')}\t{e.get('newrevid') or ''}\n"); log.flush()
        if e.get('result') == 'Success': purge.append(t); n += 1
    while len(purge) >= 50: wk.purge(purge[:50]); purge = purge[50:]
if purge: wk.purge(purge)
left = len(rows) - sum(1 for _ in [0])  # informational only
print('EDITED', n, 'remaining approx', len(rows) - n)
