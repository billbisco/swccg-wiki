# Dump the infobox fields of every card page (pages with {{Card) for the same-title / lineage analysis.
import json, re, sys, time, urllib.parse, urllib.request
A = "https://swccg.com/wiki/api.php"


def q(**k):
    k['format'] = 'json'
    err = None
    for i in range(6):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(A, data=urllib.parse.urlencode(k).encode()), timeout=120))
        except Exception as e:  # noqa
            err = e; time.sleep(5 * (i + 1))
    raise err


F = ['title', 'display_title', 'side', 'type', 'subtype', 'set', 'era', 'publisher', 'versions', 'hatnote', 'underlying_card',
     'uniqueness', 'version_label', 'released', 'image', 'card_uid', 'set_band', 'persona', 'extra_info', 'extra_sections', 'model']
import os
DATA=os.environ.get('RS_DATA',os.path.join(os.path.dirname(os.path.abspath(__file__)),'data')); os.makedirs(DATA,exist_ok=True)
out = open(os.path.join(DATA,'cards.jsonl'), 'w'); c = {}; n = 0
while True:
    r = q(action='query', generator='allpages', gapnamespace=0, gapfilterredir='nonredirects', gaplimit=50, prop='revisions',
          rvprop='content', rvslots='main', **c)
    for p in r['query']['pages'].values():
        n += 1
        if 'revisions' not in p: continue
        t = p['revisions'][0]['slots']['main']['*']
        if '{{Card\n' not in t and '{{Card|' not in t: continue
        d = {'page': p['title']}
        for m in re.finditer(r'^\|(\w+)=(.*?)(?=^\|\w+=|^\}\})', t, re.M | re.S):
            if m.group(1) in F:
                d[m.group(1)] = re.sub(r'<ref[^>]*?/>|<ref[^>]*>.*?</ref>', '', m.group(2), flags=re.S).strip()[:400]
        hn = re.search(r'\{\{Hatnote\|(.*?)\}\}\n', t)
        if hn and 'hatnote' not in d: d['hatnote'] = hn.group(1)[:400]
        out.write(json.dumps(d) + '\n')
    if 'continue' not in r: break
    c = dict(r['continue'])
    if n % 5000 < 50: print(n, file=sys.stderr, flush=True)
    time.sleep(0.3)
print('done', n, file=sys.stderr)
