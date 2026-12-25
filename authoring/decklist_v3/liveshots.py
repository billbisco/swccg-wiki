import sys, re, urllib.parse
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    for t in sys.argv[1:]:
        slug = re.sub(r'[^A-Za-z0-9]+', '_', t)[:80]
        for vw, tag in ((1280, 'desktop'), (400, 'phone')):
            pg = b.new_page(viewport={'width': vw, 'height': 900})
            import time
            for k in range(4):
                try:
                    pg.goto('https://swccg.com/wiki/index.php?title=' + urllib.parse.quote(t.replace(' ', '_')), wait_until='load', timeout=90000); break
                except Exception as e:
                    time.sleep(20)
            if False: pg.goto('https://swccg.com/wiki/index.php?title=' + urllib.parse.quote(t.replace(' ', '_')), wait_until='load', timeout=90000)
            h = pg.evaluate("() => Math.max(document.documentElement.scrollHeight, document.body.scrollHeight, ...Array.from(document.querySelectorAll('#content,#mw-content-text,.mw-body')).map(e => e.getBoundingClientRect().bottom + window.scrollY)) + 40")
            pg.set_viewport_size({'width': vw, 'height': min(int(h), 16000)}); pg.wait_for_timeout(1500)
            pg.screenshot(path=f'/mnt/user-data/outputs/v3/live/{slug}-{tag}.png'); pg.close()
        print('ok', t)
    b.close()
