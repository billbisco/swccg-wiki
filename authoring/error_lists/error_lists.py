'''Daily check of the wiki's own error lists. Read only; infobox_daily.py runs it (one line in checks.txt).

Exit 0: every list is empty. Exit 1: something is on a list; each title is named. The lists are kept empty, so every title
in the report is new since the last clean run. All lists come from the live wiki: it makes its special pages on request.'''
import sys, re
from wkq import q

SHOW = 12
CATS = ['Pages with reference errors', 'Pages using duplicate arguments in template calls', 'Pages with script errors',
        'Pages with template loops', 'Card pages with unknown parameters', 'Pages with ignored display titles',
        'Pages with broken file links']
LISTS = [('Wantedtemplates', 'Templates that are used but do not exist'), ('Wantedcategories', 'Categories without a page'),
         ('Uncategorizedpages', 'Pages without a category'), ('DoubleRedirects', 'Redirects to a redirect'), ('BrokenRedirects', 'Redirects to a missing page')]
FINE = {'Uncategorizedpages': {'Main Page'},                                                     # it has no category on purpose
        'Card pages with unknown parameters': {'SWCCG Wiki:Samples/Original Virtual Luke Skywalker image viewer'}}  # a sample, not a card page
LINKED = 200                                          # missing pages that are linked: 112 on 26 December 2026, nearly all on talk pages

def members(cat):
    out, more = [], {}
    while True:
        r = q(action='query', list='categorymembers', cmtitle='Category:' + cat, cmlimit=500, **more)
        out += [x['title'] for x in r['query']['categorymembers']]
        if 'continue' not in r: return out
        more = r['continue']
def special(name):
    out, more = [], {}
    while True:
        r = q(action='query', list='querypage', qppage=name, qplimit=500, **more)['query']['querypage']
        if r.get('cached') not in (None, False): raise RuntimeError('%s is a stored copy, not a live list' % name)
        out += [(x['title'], int(x.get('value') or 0)) for x in r['results']]
        if len(r['results']) < 500: return out
        more = {'qpoffset': len(out)}
def exists(titles):
    '''Titles that exist now. The lists of missing things can lag behind a page that was just made.'''
    have = set()
    for i in range(0, len(titles), 50):
        for p in q(action='query', titles='|'.join(titles[i:i + 50]))['query']['pages']:
            p = p if isinstance(p, dict) else {}
            if 'missing' not in p or p.get('missing') is False or p.get('known'): have.add(p.get('title'))
    return have
def say(name, titles):
    print('%s: %d' % (name, len(titles)))
    for t in titles[:SHOW]: print('  ' + t)
    if len(titles) > SHOW: print('  and %d more' % (len(titles) - SHOW))

def main():
    found = 0; counts = []
    for c in CATS:
        t = [x for x in members(c) if x not in FINE.get(c, ())]; found += len(t); counts.append(len(t))
        if t: say(c, t)
    for name, label in LISTS:
        t = [x for x, _ in special(name) if x not in FINE.get(name, ())]
        if name in ('Wantedtemplates', 'Wantedcategories') and t: have = exists(t); t = [x for x in t if x not in have]
        found += len(t); counts.append(len(t))
        if t: say(label, t)
    w = sorted(special('Wantedpages'), key=lambda x: -x[1])
    if len(w) > LINKED: found += 1; say('Missing pages that are linked (more than %d)' % LINKED, ['%s, %d links' % x for x in w])
    print('%d lists | titles on them %d | missing pages that are linked %d (limit %d)' % (len(counts), sum(counts), len(w), LINKED))
    return 1 if found else 0
if __name__ == '__main__': sys.exit(main())
