import sys, asyncio
from playwright.async_api import async_playwright
url, out, name = sys.argv[1], sys.argv[2], sys.argv[3]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
        for w in (1280, 400):
            pg = await b.new_page(viewport={'width': w, 'height': 900}, device_scale_factor=2)
            await pg.goto(url, wait_until='networkidle', timeout=90000)
            h = await pg.evaluate('Math.max(document.documentElement.scrollHeight, document.body.scrollHeight, document.querySelector("#content") ? document.querySelector("#content").getBoundingClientRect().bottom + 200 : 0)')
            await pg.set_viewport_size({'width': w, 'height': int(min(h, 16000))})
            await pg.wait_for_timeout(500)
            await pg.screenshot(path=f'{out}/{name}-{"desktop-1280" if w == 1280 else "phone-400"}.png')
            print(w, h)
            await pg.close()
        await b.close()
asyncio.run(main())
