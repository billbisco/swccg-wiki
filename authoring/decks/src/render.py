"""Samples: the block's wikitext is run through the live parser (action=parse, signed out) and put into the live card page in a local browser."""
import re,os,sys,json,urllib.parse,asyncio
from block import ROWS,USED,DISPLAY,line,BROWSER
from cards import CARD
from api import call
from playwright.async_api import async_playwright
O=(__import__('os').environ['DECKS_DIR'] + '/samples/');os.makedirs(O,exist_ok=True)
S=[('1-largest','Heading For The Medical Frigate'),('2-near-100','Bespin: Cloud City'),('3-one-deck','Blaster Scope'),('4-no-deck',sys.argv[1]),('5-virtual','Vengeance (V)')]
def wikitext(p):
    if p not in ROWS:return ''
    r=ROWS[p];a=[str(r['n']),str(r['all']) if r['all']!=r['n'] else '',str(r['y1']),str(r['y2']) if r['y2']!=r['y1'] else '']+[str(x) for x in r['decks']]
    t=re.sub(r'</?includeonly>','',DISPLAY)
    for i in range(1,10):t=re.sub(r'\{\{\{%d(\|)?\}\}\}'%i,lambda m:a[i-1] if i<=len(a) else '',t)
    t=t.replace('{{{page}}}',p)
    return re.sub(r'\{\{Card decks/deck\|(\d*)\}\}',lambda m:line(USED[int(m[1])]) if m[1] else '',t)
def alt(p):
    r=ROWS[p];o="<h2>Decks</h2>\nThis card is in '''{:,}''' [[Decklists|decklists]] on this wiki, from {} to {}{}.\n".format(r['n'],r['y1'],r['y2'],' ({:,} counting its other versions)'.format(r['all']) if r['all']!=r['n'] else '')
    o+='{| class="wikitable" style="width:100%"\n! Finish !! Event !! Deck !! Player\n'
    from block import ordn
    for i in r['decks']:
        d=USED[i];o+='|-\n| {} || [[{}]] || [[{}|{}]] || [[{}]]\n'.format(ordn(d['rank']) if d['rank'] else d['finish'] or d['stage'],d['event']['page'],d['page'],d['strategy'],d['players'][0]['page'])
    return o+'|-\n| colspan="4" | [%s All %s decks]\n|}'%(BROWSER.replace('{{{page}}}',p),'{:,}'.format(r['n']))
def html(t):
    return call(action='parse',text=t,title='Sandbox',contentmodel='wikitext',prop='text',disablelimitreport=1,disableeditsection=1)['parse']['text'] if t else ''
JS='''(h)=>{const b=document.querySelector('.card-body');const s=document.createElement('div');s.id='newblock';s.innerHTML=h;
 const inner=s.querySelector('.mw-parser-output')||s;const order=['Pulled by','Pulls','Canceled by','Cancels','Matching','Matching weapons','Also known as','Characteristics','Counterpart','Underlying card for','Easter egg','Related sites','See Also','Changes','Sources','References'];
 let t=null;for(const x of b.querySelectorAll('h2')){if(order.includes(x.textContent.trim())){t=x;break}}
 const m=document.createElement('div');m.id='newblock';while(inner.firstChild)m.appendChild(inner.firstChild);
 let n=t;if(n&&n.parentElement.classList.contains('mw-heading'))n=n.parentElement;
 n?n.parentElement.insertBefore(m,n):b.appendChild(m);
 return [t&&t.textContent,m.getBoundingClientRect().height,m.scrollWidth,document.documentElement.scrollWidth]}'''
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'],proxy={'server':os.environ['HTTPS_PROXY']})
        jobs=[(n,t,wikitext(t)) for n,t in S]+[('1-largest-alternative-table',S[0][1],alt(S[0][1]))]
        for n,t,w in jobs:
            open(O+n+'.wikitext.txt','w').write(w or '(no decklist on the wiki lists this card in any version: the block prints nothing)\n');h=html(w)
            if 'error' in h:print('ERROR in',n,re.findall(r'class="error[^>]*>[^<]*',h))
            open(O+n+'.html','w').write(h)
            for wd in(1280,400):
                pg=await b.new_page(viewport={'width':wd,'height':900},ignore_https_errors=False)
                await pg.goto('https://swccg.com/wiki/'+urllib.parse.quote(t.replace(' ','_')),wait_until='load',timeout=90000)
                r=await pg.evaluate(JS,h) if h else None
                await pg.wait_for_timeout(600)
                H=await pg.evaluate("Math.max(document.documentElement.scrollHeight,document.body.scrollHeight)")
                await pg.set_viewport_size({'width':wd,'height':int(min(H,9000))});await pg.wait_for_timeout(300)
                await pg.screenshot(path=O+'%s-%d.png'%(n,wd))
                if h:
                    e=await pg.query_selector('#newblock');bb=await e.bounding_box();y=max(0,bb['y']-260)
                    await pg.screenshot(path=O+'%s-%d-closeup.png'%(n,wd),clip={'x':0,'y':y,'width':wd,'height':min(bb['height']+420,H-y)})
                print(n,wd,r,flush=True);await pg.close();await asyncio.sleep(1)
        await b.close()
asyncio.run(main())
