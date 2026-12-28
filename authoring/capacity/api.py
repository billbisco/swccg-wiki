'''Read-only wiki API helper: signed out, at most one request a second.'''
import json, time, urllib.parse, urllib.request
API = 'https://swccg.com/wiki/api.php'; _t = [0.0]
def call(**k):
    k.update(format='json', formatversion='2')
    w = _t[0] + 1.1 - time.time()
    if w > 0: time.sleep(w)
    r = urllib.request.Request(API, urllib.parse.urlencode(k).encode(), {'User-Agent': 'swccg-wiki-reader/1.0'})
    try: return json.load(urllib.request.urlopen(r, timeout=90))
    finally: _t[0] = time.time()
def texts(ts):
    o = {}
    for i in range(0, len(ts), 40):
        r = call(action='query', prop='revisions', rvprop='content', rvslots='main', titles='|'.join(ts[i:i + 40]))
        for p in r['query']['pages']: o[p['title']] = p['revisions'][0]['slots']['main']['content'] if p.get('revisions') else None
    return o
