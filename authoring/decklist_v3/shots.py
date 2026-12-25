import json, sys, re, urllib.request, urllib.parse
from playwright.sync_api import sync_playwright
API = 'https://swccg.com/wiki/api.php'
R = {json.loads(l)['t']: json.loads(l) for l in open('dry2/report.jsonl')}
pages = sys.argv[1:]
def parse(title, text):
    q = dict(action='parse', format='json', formatversion=2, title=title, text=text, prop='text', contentmodel='wikitext', disableeditsection=1)
    req = urllib.request.Request(API, data=urllib.parse.urlencode(q).encode(), headers={'User-Agent': 'swccg-wiki-maint/1.0'})
    return json.load(urllib.request.urlopen(req, timeout=120))['parse']['text']
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    for t in pages:
        r = R[t]; new = open('dry2/new/' + r['file']).read()
        html = parse(t, new)
        slug = re.sub(r'[^A-Za-z0-9]+', '_', t)[:80]
        for vw, tag in ((1280, 'desktop'), (400, 'phone')):
            pg = b.new_page(viewport={'width': vw, 'height': 900})
            pg.goto('https://swccg.com/wiki/index.php?title=' + urllib.parse.quote(t.replace(' ', '_')), wait_until='load', timeout=90000)
            sel = '#mw-content-text'
            def shot(name):
                el = pg.locator('#Decklist').first
                h = pg.evaluate("() => Math.max(document.documentElement.scrollHeight, document.body.scrollHeight, ...Array.from(document.querySelectorAll('#content,#mw-content-text,.mw-body')).map(e => e.getBoundingClientRect().bottom + window.scrollY)) + 40")
                pg.set_viewport_size({'width': vw, 'height': min(h, 16000)}); pg.wait_for_timeout(1200)
                pg.screenshot(path=f'/mnt/user-data/outputs/v3/shots/{slug}-{name}-{tag}.png')
                pg.set_viewport_size({'width': vw, 'height': 900})
            shot('before')
            pg.evaluate("(h) => { document.querySelector('#mw-content-text').innerHTML = h; }", html)
            pg.wait_for_timeout(800)
            shot('after')
            pg.close()
        print('ok', t)
    b.close()
