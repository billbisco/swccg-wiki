# Usage: apply.py <slot> <nslots> [--dry] [--only title,...]   #1741 bot pass; resumable (ev/done.jsonl), time-boxed.
import sys, os, json, time, hashlib, re
H = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(H)
slot, ns = int(sys.argv[1]), int(sys.argv[2]); dry = '--dry' in sys.argv
only = sys.argv[sys.argv.index('--only') + 1].split('|') if '--only' in sys.argv else None
sys.path.insert(0, os.path.join(W, 'slot%d' % slot)); import wk
sys.path.insert(0, H); from link_core import *
sys.path.insert(0, os.path.expanduser('~/mnt/.grok/swccg-wiki/authoring')); import style_lint as SL
TB = float(os.environ.get('TIMEBOX', '140'))
def safe(t): return re.sub(r'[^\w.()-]+', '_', t)[:150] + '_' + hashlib.md5(t.encode()).hexdigest()[:6]
done = set()
DF = os.path.join(W, 'ev', os.environ.get('DONE', 'done.jsonl'))
if os.path.exists(DF):
    for l in open(DF, encoding='utf-8'): done.add(json.loads(l)['page'])
plan = [json.loads(l) for l in open(os.path.join(W, os.environ.get('PLAN', 'plan.jsonl')), encoding='utf-8')]
todo = [d for d in plan if d['page'] not in done and int(hashlib.md5(d['page'].encode()).hexdigest(), 16) % ns == slot - 1]
if only: todo = [d for d in plan if d['page'] in only]
print('slot', slot, 'todo', len(todo), flush=True)
t0 = time.time(); n = {'edit': 0, 'skip': 0, 'nochange': 0}
log = open(DF if not dry else os.path.join(W, 'dry.jsonl'), 'a', encoding='utf-8')
for i in range(0, len(todo), 25):
    if time.time() - t0 > TB: print('TIMEBOX'); break
    batch = todo[i:i + 25]
    r = wk.call(action='query', prop='revisions', rvprop='ids|timestamp|content|sha1|user', rvslots='main', titles='|'.join(d['page'] for d in batch), curtimestamp=1)
    start = r.get('curtimestamp'); pages = {p['title']: p for p in r['query']['pages']}
    norm_ = {x['from']: x['to'] for x in r['query'].get('normalized', [])}
    for d in batch:
        if time.time() - t0 > TB: break
        p = pages.get(norm_.get(d['page'], d['page']))
        rec = dict(page=d['page'], words=d['words'])
        if not p or 'revisions' not in p: rec.update(result='skip', why='missing'); log.write(json.dumps(rec) + '\n'); n['skip'] += 1; continue
        rv = p['revisions'][0]; old = rv['slots']['main']['content']
        if hashlib.sha1(old.encode()).hexdigest() != rv['sha1']: rec.update(result='skip', why='sha1 mismatch on fetch'); log.write(json.dumps(rec) + '\n'); n['skip'] += 1; continue
        new, did, sk = apply(old, P[d['page']], d['words'])
        rec.update(base=rv['revid'], base_user=rv['user'], linked=did, notlinked=sk)
        if not did: rec.update(result='nochange'); log.write(json.dumps(rec, ensure_ascii=False) + '\n'); n['nochange'] += 1; continue
        if unlink(new, did) != old: rec.update(result='skip', why='diff check failed'); log.write(json.dumps(rec, ensure_ascii=False) + '\n'); n['skip'] += 1; continue
        fo, _ = SL.lint(old, d['page'], None); fn, _ = SL.lint(new, d['page'], None)
        newf = sorted(set(fn) - set(fo))
        rec.update(lint_before=len(fo), lint_after=len(fn))
        if newf: rec.update(result='skip', why='new lint flags', flags=newf[:5]); log.write(json.dumps(rec, ensure_ascii=False) + '\n'); n['skip'] += 1; continue
        if dry:
            rec.update(result='dry', new_excerpt=[new[max(0, new.find(f"[[{target(w)}") - 60): new.find(f"[[{target(w)}") + 80] for w, _, _ in did])
            log.write(json.dumps(rec, ensure_ascii=False) + '\n'); continue
        open(os.path.join(W, 'ev', 'pre', safe(d['page']) + '.%d.wiki' % rv['revid']), 'w', encoding='utf-8').write(old)
        summ = 'Link characteristic page%s: %s (swccg-guild/work#1741)' % ('s' if len(did) > 1 else '', ', '.join(target(w) for w, _, _ in did))
        e = wk.call(True, action='edit', title=d['page'], text=new, summary=summ, bot=1, nocreate=1, baserevid=rv['revid'],
                    basetimestamp=rv['timestamp'], starttimestamp=start, token=wk.token())
        if 'error' in e or e.get('edit', {}).get('result') != 'Success':
            rec.update(result='skip', why='edit error', err=str(e.get('error', e))[:300]); log.write(json.dumps(rec, ensure_ascii=False) + '\n'); n['skip'] += 1; continue
        nr = e['edit'].get('newrevid'); rec.update(result='edit', newrevid=nr, sha1_new=hashlib.sha1(new.encode()).hexdigest())
        if nr: wk.review(nr)
        log.write(json.dumps(rec, ensure_ascii=False) + '\n'); log.flush(); n['edit'] += 1
print(n, 'elapsed', int(time.time() - t0))
