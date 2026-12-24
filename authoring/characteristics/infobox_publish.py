'''Publish the Species / Characteristics infobox buckets that differ from the live ones.
Refresh in full: python3 dump_wk.py data/wiki_cards.jsonl (repeat until DONE) ; python3 infobox.py out ;
python3 infobox_publish.py out ; python3 infobox_lint.py (expect "problems 0"). Pull the repo first: the judgment files change.'''
import sys, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wkq; wk = wkq.wk
T = {'Template:Card characteristic/data/' + os.path.basename(f)[7:-5]: open(f, encoding='utf-8').read() for f in sorted(glob.glob(sys.argv[1] + '/bucket_*.wiki'))}
r = wk.call(action='query', prop='revisions', rvprop='ids|content', rvslots='main', titles='|'.join(T))
L = {p['title']: None if p.get('missing') else p['revisions'][0] for p in r['query']['pages']}
bad = 0
for t, x in T.items():
    v = L.get(t)
    if v and v['slots']['main']['content'].strip() == x.strip(): continue
    kw = dict(baserevid=v['revid'], nocreate=1) if v else dict(createonly=1)
    e = wk.call(True, action='edit', title=t, text=x, summary='Species and characteristics for the card infobox, regenerated from card data', bot=1, token=wk.token(), **kw)
    rev = e.get('edit', {}).get('newrevid')
    if rev: wk.review(rev)
    else: bad += 1
    print(t, rev or e)
    if not v: print('NEW bucket: add its letter to Template:Card characteristic/data')
sys.exit(1 if bad else 0)
