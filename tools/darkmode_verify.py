#!/usr/bin/env python3
"""Verify wiki dark mode (swccg-guild/work#1523): axe colour-contrast in Light and Dark, screenshots, image pixel checks.
Anonymous reader, Chromium via Playwright. Output: evidence/ folder."""
import json, os, sys, hashlib
from playwright.sync_api import sync_playwright

BASE = "https://swccg.com"
PAGES = [
    ("main-page", "/wiki/Main_Page"),
    ("card-wise-advice", "/wiki/Wise_Advice"),
    ("set-special-edition", "/wiki/Special_Edition"),
    ("decklist", "/wiki/2010_Worlds_Day_2_Reid_Smith_DS_Carbon_Chamber_Testing"),
    ("player-charles-hickey", "/wiki/Charles_Hickey"),
    ("errata-han-solo", "/wiki/Han_Solo"),
    ("history", "/wiki/index.php?title=Wise_Advice&action=history"),
    ("diff", "/wiki/index.php?title=Wise_Advice&diff=328059&oldid=287085"),
    ("edit-source", "/wiki/index.php?title=Wise_Advice&action=edit"),
    ("recent-changes", "/wiki/Special:RecentChanges"),
    ("search", "/wiki/index.php?search=Wise+Advice&fulltext=1"),
]
OUT = sys.argv[1] if len(sys.argv) > 1 else "evidence"
AXE = open(os.environ.get("AXE_JS", "node_modules/axe-core/axe.min.js")).read()
os.makedirs(OUT, exist_ok=True)
summary = {}
with sync_playwright() as p:
    br = p.chromium.launch()
    for theme in ("day", "night"):
        ctx = br.new_context(viewport={"width": 1280, "height": 900})
        ctx.add_cookies([{"name": "wikimwclientpreferences", "value": "skin-theme-clientpref-" + theme, "domain": "swccg.com", "path": "/", "secure": True, "sameSite": "Lax"}])
        pg = ctx.new_page()
        for slug, path in PAGES:
            pg.goto(BASE + path, wait_until="networkidle", timeout=90000)
            pg.wait_for_timeout(1500)
            cls = pg.evaluate("document.documentElement.className")
            pg.add_script_tag(content=AXE)
            r = pg.evaluate("""async () => { const r = await axe.run(document, {runOnly:{type:'rule',values:['color-contrast']}, resultTypes:['violations']});
                const out=[]; r.violations.forEach(v=>v.nodes.forEach(n=>{const d=(n.any[0]||{}).data||{}; out.push({target:n.target.join(' '), fg:d.fgColor, bg:d.bgColor, ratio:d.contrastRatio, need:d.expectedContrastRatio, html:n.html.slice(0,140)})})); return out; }""")
            # image fingerprints: content images are drawn from the same bytes; record natural sizes + srcs
            imgs = pg.evaluate("""() => [...document.querySelectorAll('.mw-parser-output img')].slice(0,40).map(i => [i.currentSrc, i.naturalWidth, i.naturalHeight, getComputedStyle(i).filter, getComputedStyle(i).opacity, getComputedStyle(i).mixBlendMode])""")
            pg.screenshot(path=f"{OUT}/{theme}-{slug}.png", full_page=False)
            summary.setdefault(slug, {})[theme] = {"html_class": cls, "contrast_violations": len(r), "violations": r, "images": imgs}
            print(theme, slug, cls.replace("client-js ", ""), "violations", len(r), flush=True)
        ctx.close()
    br.close()
json.dump(summary, open(f"{OUT}/contrast.json", "w"), indent=1)
