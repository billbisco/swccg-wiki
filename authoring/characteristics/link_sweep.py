import sys, os, json, hashlib, re, collections, time
H = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(H)
sys.path.insert(0, os.path.join(W, 'slot1')); import wk
sys.path.insert(0, H); from link_core import *
def safe(t): return re.sub(r'[^\w.()-]+', '_', t)[:150] + '_' + hashlib.md5(t.encode()).hexdigest()[:6]
L = {}
for l in open(os.path.join(W, 'ev', os.environ.get('DONE','done.jsonl')), encoding='utf-8'): d = json.loads(l); L[d['page']] = d
out = {}; OF = os.path.join(W, 'ev', os.environ.get('SWEEP','sweep.jsonl'))
if os.path.exists(OF):
    for l in open(OF): d = json.loads(l); out[d['page']] = d
todo = [p for p in L if p not in out]; t0 = time.time(); f = open(OF, 'a')
for i in range(0, len(todo), 50):
    if time.time() - t0 > 140: print('TIMEBOX'); break
    b = todo[i:i + 50]
    r = wk.call(action='query', prop='revisions|flagged', rvprop='ids|content|sha1|user|comment', rvslots='main', titles='|'.join(b))
    for p in r['query']['pages']:
        t = p['title']; rv = p['revisions'][0]; txt = rv['slots']['main']['content']
        ok_sha = hashlib.sha1(txt.encode()).hexdigest() == rv['sha1']
        linked = [w for w in L[t]['words'] if re.search(r'\[\[' + re.escape(target(w)) + r'[|\]]', txt)]
        ours = '#1741' in (rv.get('comment') or '')
        if ours: open(os.path.join(W, 'ev', 'post', safe(t) + '.%d.wiki' % rv['revid']), 'w', encoding='utf-8').write(txt)
        fl = p.get('flagged') or {}
        rec = dict(page=t, revid=rv['revid'], user=rv['user'], ours_latest=ours, sha1_ok=ok_sha, sha1=rv['sha1'],
                   linked=linked, notlinked=[w for w in L[t]['words'] if w not in linked], stable=fl.get('stable_revid'), pending=('pending_since' in fl))
        f.write(json.dumps(rec, ensure_ascii=False) + '\n'); f.flush()
print(len(out) + len(todo), 'elapsed', int(time.time() - t0))
