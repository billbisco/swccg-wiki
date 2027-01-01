const {test}=require('node:test');
const assert=require('node:assert/strict');
const {JSDOM}=require('jsdom');
const fs=require('node:fs');
const viewer=require('../chrome/card-image-viewer.js');
const card={label:'Example',state:'1101_1:PC-E2',language:'en',slip:'slip.png',renditions:[
 {kind:'original',state:'1101_1:PC-E2',language:'en',file:'original.gif'},
 {kind:'remastered',state:'1101_1:PC-E2',language:'en',file:'remaster.webp'}]};
const messages={original:'Original',remastered:'Remastered',group:'Card image',setting:'Card images',save:'Save default',saved:'Saved',failed:'Save failed'};
function portrait(file){return `<div class="card-portrait"><a href="/wiki/File:${file}"><img src="/images/${file}"></a></div>`;}
function markup(key='example'){return `<div class="card-rail">${portrait('original.gif')}${portrait('remaster.webp')}${portrait('slip.png')}<div class="card-image-note"><span class="swccg-card-image-marker" data-card-image-key="${key}"></span></div><table class="card-infobox"><caption>Info</caption></table></div><p class="game-text">Exact selected publication text</p>`;}
async function fixture({guest='original',account,invalidAccount,failRead,failWrite,failLoad,legacyThenables,blockStorage,screenWidth,settingsPage=false,cardPanel=true,panel=markup(),words=messages,definition=card}={}){
 const dom=new JSDOM(`<meta name="viewport" content="width=1120"><div class="mw-parser-output">${cardPanel?panel:''}${settingsPage?'<div class="swccg-card-image-preferences-target"></div>':''}</div>`,{url:'https://wiki.swccg.com/wiki/Example'});const w=dom.window;
 if(screenWidth)Object.defineProperty(w.screen,'width',{value:screenWidth});
 const cfg={wgUserName:account?'TestBot':null,swccgCardImagePilot:{cards:{example:structuredClone(definition)},messages:words,settingsPage}};
 const calls=[];let value=invalidAccount||account;let guestValue=guest;
 Object.defineProperty(w,'localStorage',{value:{getItem(){if(blockStorage)throw Error('blocked');return guestValue;},setItem(k,v){if(blockStorage)throw Error('blocked');guestValue=v;}}});
 for(const img of w.document.querySelectorAll('img')){Object.defineProperty(img,'complete',{value:true});Object.defineProperty(img,'naturalWidth',{value:350});}
 w.mw={config:{get:k=>cfg[k]},loader:{using:()=>failLoad?Promise.reject(Error('unavailable')):Promise.resolve()},Api:function(){this.get=async p=>{calls.push(p);if(failRead)throw Error('read failed');return {query:{userinfo:{options:{'swccg-card-images':value}}}};};this.postWithToken=async(t,p)=>{calls.push(p);if(failWrite)throw Error('write failed');value=p.change.split('=')[1];return {options:'success'};};},hook:()=>({add(){}})};
 if(legacyThenables){const NativeApi=w.mw.Api;const wrap=p=>({then:(resolve,reject)=>p.then(resolve,reject)});w.mw.loader.using=()=>wrap(Promise.resolve());w.mw.Api=function(){const a=new NativeApi();this.get=p=>wrap(a.get(p));this.postWithToken=(t,p)=>wrap(a.postWithToken(t,p));};}
 viewer.start(w);await w.swccgCardImages.initialize();
 return {w,doc:w.document,cfg,calls,guestValue:()=>guestValue,accountValue:()=>value,close:()=>dom.window.close()};
}
function selected(f){return f.doc.querySelector('.swccg-card-image-stage .card-portrait:not([hidden]) img')?.getAttribute('src');}
function button(f,label){return [...f.doc.querySelectorAll('.swccg-card-image-choices button')].find(x=>x.textContent===label);}
async function save(f,value){f.doc.querySelector('select').value=value;f.doc.querySelector('form').dispatchEvent(new f.w.Event('submit',{cancelable:true}));await new Promise(setImmediate);}
test('availability matrix excludes other state/card/language and duplicate assets',()=>{
 for(const [rends,expected,pair]of [[card.renditions,'original',true],[[card.renditions[0]],'original',false],[[card.renditions[1]],'remastered',false],[[],undefined,false],[[{...card.renditions[1],state:'different'}],undefined,false],[[{...card.renditions[0],language:'ja'}],undefined,false],[[card.renditions[0],{...card.renditions[1],file:'original.gif'}],'original',false]]){
  const result=viewer.choose({...card,renditions:rends},'original',()=>true);assert.equal(result.selected?.kind,expected);assert.equal(result.pair,pair);
 }
 assert.equal(viewer.choose(card,'remastered',r=>r.kind==='original').selected.kind,'original');
 assert.equal(viewer.preference('bad'),'original');
});
test('browser entry waits for asynchronous MediaWiki startup before reading config',async()=>{
 const dom=new JSDOM(`<div class="mw-parser-output">${markup()}</div>`,{url:'https://wiki.swccg.com/wiki/Example',runScripts:'outside-only'});const w=dom.window;
 for(const image of w.document.querySelectorAll('img')){Object.defineProperty(image,'complete',{value:true});Object.defineProperty(image,'naturalWidth',{value:350});}
 w.eval(fs.readFileSync(require.resolve('../chrome/card-image-viewer.js'),'utf8'));
 assert.equal(w.RLQ.length,1);assert.equal(w.swccgCardImages,undefined);
 const cfg={wgUserName:null,swccgCardImagePilot:{cards:{example:card},messages}};w.mw={config:{get:k=>cfg[k]},hook:()=>({add(){}})};
 for(const ready of w.RLQ){assert.deepEqual(Array.from(ready[0]),['mediawiki.base']);ready[1]();}await w.swccgCardImages.initialize();assert.equal(w.document.querySelectorAll('.swccg-card-image-choices button').length,2);dom.window.close();
});
test('buttons follow stage and publisher slip and precede Info; no duplicate initialization',async()=>{
 const f=await fixture();const rail=f.doc.querySelector('.card-rail');const stage=rail.querySelector('.swccg-card-image-stage');const slip=[...rail.children].find(p=>p.querySelector('img[src="/images/slip.png"]'));const controls=rail.querySelector('.swccg-card-image-choices');
 assert.equal(stage.nextElementSibling,slip);assert.equal(slip.nextElementSibling,controls);assert.ok(controls.compareDocumentPosition(rail.querySelector('table'))&4);
 await f.w.swccgCardImages.initialize();viewer.start(f.w);await f.w.swccgCardImages.initialize();assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices').length,1);assert.equal(f.doc.querySelectorAll('form').length,0);assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices img').length,0);f.close();
});

test('signed-in browser entry waits past early mw.config until the base loader is ready',async()=>{
 const dom=new JSDOM('<div class="mw-parser-output"><div class="swccg-card-image-preferences-target"></div></div>',{url:'https://wiki.swccg.com/wiki/Settings',runScripts:'outside-only'});const w=dom.window;let stored='remastered';
 const cfg={wgUserName:'TestBot',swccgCardImagePilot:{cards:{},messages,settingsPage:true}};
 w.mw={config:{get:k=>cfg[k]},loader:{}};const pending=[];
 // Match installed startup.js: plain callbacks execute immediately, dependency entries wait.
 w.RLQ={push(entry){if(typeof entry==='function')entry();else pending.push(entry);}};
 w.eval(fs.readFileSync(require.resolve('../chrome/card-image-viewer.js'),'utf8'));
 assert.equal(w.swccgCardImages,undefined);assert.equal(pending.length,1);assert.deepEqual(Array.from(pending[0][0]),['mediawiki.base']);assert.equal(w.document.querySelectorAll('form').length,0);
 w.mw.loader.using=async()=>{};w.mw.Api=function(){this.get=async()=>({query:{userinfo:{options:{'swccg-card-images':stored}}}});this.postWithToken=async(t,p)=>{stored=p.change.split('=')[1];return{options:'success'};};};w.mw.hook=()=>({add(){}});
 for(const run of pending)run[1]();await w.swccgCardImages.initialize();assert.equal(w.document.querySelector('select').value,'remastered');w.document.querySelector('select').value='original';w.document.querySelector('form').dispatchEvent(new w.Event('submit',{cancelable:true}));await new Promise(setImmediate);assert.equal(stored,'original');assert.equal(w.document.querySelector('[role="status"]').textContent,'Saved');dom.window.close();
});
test('per-card choice changes only presentation, not text, slip or saved default',async()=>{
 const f=await fixture();const text=f.doc.querySelector('.game-text').textContent;const slip=f.doc.querySelector('img[src="/images/slip.png"]');button(f,'Remastered').click();assert.equal(selected(f),'/images/remaster.webp');assert.equal(button(f,'Remastered').getAttribute('aria-pressed'),'true');assert.equal(f.guestValue(),'original');assert.equal(f.doc.querySelector('.game-text').textContent,text);assert.equal(f.doc.querySelector('img[src="/images/slip.png"]'),slip);f.close();
});
test('keyboard keys move focus and selection',async()=>{
 const f=await fixture();button(f,'Original').dispatchEvent(new f.w.KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));assert.equal(f.doc.activeElement,button(f,'Remastered'));assert.equal(selected(f),'/images/remaster.webp');button(f,'Remastered').dispatchEvent(new f.w.KeyboardEvent('keydown',{key:'Home'}));assert.equal(selected(f),'/images/original.gif');f.close();
});
test('explicit guest default affects future views, preserving current per-card choice',async()=>{
 const f=await fixture({settingsPage:true,cardPanel:false});await save(f,'remastered');assert.equal(f.guestValue(),'remastered');const next=await fixture({guest:f.guestValue()});assert.equal(selected(next),'/images/remaster.webp');assert.equal(next.doc.querySelectorAll('form').length,0);f.close();next.close();
});
test('blocked guest storage and invalid values remain usable',async()=>{
 for(const options of [{blockStorage:true},{guest:'corrupt'}]){const f=await fixture({...options,settingsPage:true});assert.equal(selected(f),'/images/original.gif');if(options.blockStorage){await save(f,'remastered');assert.equal(f.doc.querySelector('[role="status"]').textContent,'Save failed');}f.close();}
});
test('account overrides guest; account save never modifies guest storage',async()=>{
 const f=await fixture({account:'remastered',guest:'original',settingsPage:true});assert.equal(selected(f),'/images/remaster.webp');assert.equal(f.guestValue(),'original');await save(f,'original');assert.equal(f.accountValue(),'original');assert.equal(f.guestValue(),'original');assert.ok(f.calls.every(p=>p.assert==='user'));const guest=await fixture({guest:f.guestValue()});assert.equal(selected(guest),'/images/original.gif');f.close();guest.close();
});
test('account read/write failures and invalid account values fail usefully',async()=>{
 for(const options of [{account:'remastered',failRead:true},{account:'remastered',failLoad:true},{account:'remastered',invalidAccount:'bad'},{account:'original',failWrite:true}]){const f=await fixture({...options,settingsPage:true});assert.equal(selected(f),'/images/original.gif');await save(f,'remastered');assert.equal(f.doc.querySelector('[role="status"]').textContent,options.failLoad||options.failWrite?'Save failed':'Saved');assert.equal(f.guestValue(),'original');f.close();}
});
test('MediaWiki-style thenables without catch/finally save and re-enable the form',async()=>{
 const f=await fixture({account:'original',legacyThenables:true,settingsPage:true});await save(f,'remastered');assert.equal(f.accountValue(),'remastered');assert.equal(f.doc.querySelector('[role="status"]').textContent,'Saved');assert.equal(f.doc.querySelector('form button').disabled,false);f.close();
});
test('image failure hides the pair and falls back, retaining preference',async()=>{
 const f=await fixture({guest:'remastered'});const im=f.doc.querySelector('img[src="/images/remaster.webp"]');im.dispatchEvent(new f.w.Event('error'));assert.equal(selected(f),'/images/original.gif');assert.equal(f.doc.querySelector('.swccg-card-image-choices').hidden,true);assert.equal(f.guestValue(),'remastered');im.dispatchEvent(new f.w.Event('load'));assert.equal(selected(f),'/images/remaster.webp');assert.equal(f.doc.querySelector('.swccg-card-image-choices').hidden,false);f.close();
});
test('single rendition has no visible pair and unknown markers retain native fallback',async()=>{
 const f=await fixture({definition:{...card,renditions:[card.renditions[1]]}});assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices,.swccg-card-image-stage').length,0);assert.equal(f.doc.querySelectorAll('.card-portrait:not([hidden])').length,3);f.close();const n=await fixture({definition:{...card,renditions:[]}});assert.equal(n.doc.querySelectorAll('.swccg-card-image-choices').length,0);assert.equal(n.doc.querySelectorAll('.card-portrait').length,3);n.close();
});
test('interface localization is independent of English image language',async()=>{
 const f=await fixture({words:{...messages,original:'オリジナル',remastered:'リマスター'}});assert.ok(button(f,'オリジナル'));button(f,'リマスター').click();assert.equal(selected(f),'/images/remaster.webp');f.close();
});
test('phone viewport adjustment is limited to allowlisted pilot script activation',async()=>{
 const phone=await fixture({screenWidth:390});assert.equal(phone.doc.querySelector('meta[name="viewport"]').content,'width=device-width, initial-scale=1');phone.close();
 const desktop=await fixture({screenWidth:1920});assert.equal(desktop.doc.querySelector('meta[name="viewport"]').content,'width=1120');desktop.close();
 const dom=new JSDOM('<meta name="viewport" content="width=1120">');Object.defineProperty(dom.window.screen,'width',{value:390});dom.window.mw={config:{get:()=>undefined}};viewer.start(dom.window);assert.equal(dom.window.document.querySelector('meta').content,'width=1120');dom.window.close();
});
test('replacing selected card/language recomputes availability without duplicate controls',async()=>{
 const f=await fixture();f.cfg.swccgCardImagePilot.cards.example={...card,language:'ja',renditions:[{...card.renditions[1],language:'ja'}]};await f.w.swccgCardImages.initialize();assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices,.swccg-card-image-stage').length,0);assert.equal(f.doc.querySelectorAll('.card-rail > .card-portrait:not([hidden])').length,3);f.cfg.swccgCardImagePilot.cards.example=card;await f.w.swccgCardImages.initialize();assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices').length,1);assert.equal(f.doc.querySelectorAll('.swccg-card-image-stage').length,1);f.close();
});

test('card pages never receive saved-default controls, even with an unrelated target',async()=>{
 const f=await fixture();const trap=f.doc.createElement('div');trap.className='swccg-card-image-preferences-target';f.doc.querySelector('.mw-parser-output').prepend(trap);await f.w.swccgCardImages.initialize();
 assert.equal(f.doc.querySelectorAll('form,select,.swccg-card-image-status').length,0);assert.equal(trap.children.length,0);assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices button').length,2);f.close();
});

test('dedicated settings page contains one default form and no card selector',async()=>{
 const f=await fixture({settingsPage:true,cardPanel:false});await f.w.swccgCardImages.initialize();assert.equal(f.doc.querySelectorAll('.swccg-card-image-settings').length,1);assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices').length,0);assert.equal(f.doc.querySelector('form').parentElement.className,'swccg-card-image-preferences-target');await save(f,'remastered');assert.equal(f.guestValue(),'remastered');assert.equal(f.doc.querySelector('[role="status"]').textContent,'Saved');f.close();
});

test('a settings page without its native target does not prepend a form to article content',async()=>{
 const f=await fixture();f.cfg.swccgCardImagePilot.settingsPage=true;await f.w.swccgCardImages.initialize();assert.equal(f.doc.querySelectorAll('form').length,0);f.close();
});

// work#443 follow-up (Dec 2026): stale/wrong manifest entries must never hide page images.
async function page(html,definition,opts={}){
 const dom=new JSDOM(`<div class="mw-parser-output">${html}</div>`,{url:'https://wiki.swccg.com/wiki/Example'});const w=dom.window;
 for(const img of w.document.querySelectorAll('img')){Object.defineProperty(img,'complete',{value:true});Object.defineProperty(img,'naturalWidth',{value:350});}
 const cfg={wgUserName:null,swccgCardImagePilot:{cards:{example:definition},messages,settingsPage:false}};
 Object.defineProperty(w,'localStorage',{value:{getItem(){return opts.guest||'original';},setItem(){}}});
 w.mw={config:{get:k=>cfg[k]},loader:{using:async()=>{}},hook:()=>({add(){}})};viewer.start(w);await w.swccgCardImages.initialize();return {w,doc:w.document};
}
const note='<div class="card-image-note"><span class="swccg-card-image-marker" data-card-image-key="example"></span></div><table class="card-infobox"><caption>Info</caption></table>';
function visible(f){return [...f.doc.querySelectorAll('.card-rail img')].filter(i=>!i.closest('[hidden]')).map(i=>i.getAttribute('src'));}
test('a later slip or errata sheet stays visible, before the buttons',async()=>{
 const f=await page(`<div class="card-rail">${portrait('original.gif')}${portrait('remaster.webp')}${portrait('slip.png')}${portrait('slip-2008.png')}${note}</div>`,card);
 assert.deepEqual(visible(f),['/images/original.gif','/images/slip.png','/images/slip-2008.png']);
 const controls=f.doc.querySelector('.swccg-card-image-choices');assert.equal(controls.previousElementSibling.querySelector('img').getAttribute('src'),'/images/slip-2008.png');assert.equal(controls.hidden,false);f.w.close();
});
test('a manifest slip naming another card does not hide the page slip',async()=>{
 const f=await page(`<div class="card-rail">${portrait('original.gif')}${portrait('remaster.webp')}${portrait('right-slip.png')}${note}</div>`,{...card,slip:'other-card-slip.png'});
 assert.deepEqual(visible(f),['/images/original.gif','/images/right-slip.png']);const c=f.doc.querySelector('.swccg-card-image-choices');assert.ok(c.compareDocumentPosition(f.doc.querySelector('img[src="/images/right-slip.png"]'))&2);assert.ok(c.compareDocumentPosition(f.doc.querySelector('table'))&4);f.w.close();
});
test('a manifest remaster naming another card leaves the page remaster visible and shows no pair',async()=>{
 const wrong={...card,renditions:[card.renditions[0],{...card.renditions[1],file:'light-side-remaster.webp'}]};
 const f=await page(`<div class="card-rail">${portrait('original.gif')}${portrait('remaster.webp')}${portrait('slip.png')}${note}</div>`,wrong);
 assert.deepEqual(visible(f),['/images/original.gif','/images/remaster.webp','/images/slip.png']);assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices').length,0);f.w.close();
});
test('printed page language different from the mapping language leaves the page untouched',async()=>{
 const f=await page(`<div class="card-rail">${portrait('original.gif')}${portrait('remaster.webp')}${note}</div><div class="card-body"><div lang="de">Text</div></div>`,card);
 assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices').length,0);assert.equal(visible(f).length,2);f.w.close();
 const g=await page(`<div class="card-rail">${portrait('original.gif')}${portrait('remaster.webp')}${note}</div><div class="card-body"><div lang="en">Text</div></div>`,card);
 assert.equal(g.doc.querySelectorAll('.swccg-card-image-choices button').length,2);g.w.close();
});
test('a trimmed remaster window is recognised as the remastered rendition',async()=>{
 const trimmed='<div class="card-remaster-window"><div><a href="/wiki/File:remaster.webp"><img src="/images/remaster.webp"></a></div></div>';
 const f=await page(`<div class="card-rail">${portrait('original.gif')}${trimmed}${portrait('slip.png')}${note}</div>`,card,{guest:'remastered'});
 assert.deepEqual(visible(f),['/images/remaster.webp','/images/slip.png']);assert.equal(f.doc.querySelector('.swccg-card-image-choices').hidden,false);f.w.close();
});

/* work#443 R1/AC7: set-table thumbnails and CardLink hovers follow the saved default. */
const T='/wiki/images';
const thumbs={boshek:{language:'en',renditions:[
 ['original',`${T}/1/1d/Holotable-OVS1-BoShek-v17.gif`,350,490],
 ['remastered',`${T}/0/09/OVS1-01-BoShek-remaster.webp`,745,1039]]}};
const remThumb=w=>`${T}/thumb/0/09/OVS1-01-BoShek-remaster.webp/${w}px-OVS1-01-BoShek-remaster.webp.png`;
const remImg=(w,h)=>`<img src="${remThumb(w)}" width="${w}" height="${h}" class="mw-file-element" srcset="${remThumb(w*1.5)} 1.5x, ${remThumb(w*2)} 2x">`;
const setTable=`<table class="wikitable"><tr><td><img src="${T}/thumb/a/ab/VS1O-01-Bo_Shek.png/320px-VS1O-01-Bo_Shek.png" width="320" height="100"></td><td><a href="/wiki/BoShek"><img id="t200" ${remImg(200,279).slice(5)}</a></td><td><img id="t120" ${remImg(120,167).slice(5)}</td></tr></table>`;
const cardLink=`<span class="swccg-card-link" id="cl" data-card-image="https://swccg.com${T}/0/09/OVS1-01-BoShek-remaster.webp"><a href="/wiki/BoShek">BoShek (V)</a></span>`;
async function consumerFixture({guest=null,account,defaultPreference,body=setTable+cardLink,lang='en',htmlLang='en',thumbMap=thumbs,messages:words}={}){
 const dom=new JSDOM(`<!doctype html><html lang="${htmlLang}"><head><meta name="viewport" content="width=1120"></head><body><div class="mw-parser-output" lang="${lang}">${body}</div><p id="outside">${remImg(200,279)}</p></body></html>`,{url:'https://swccg.com/wiki/Virtual_Set_1:_Legacy'});const w=dom.window;
 Object.defineProperty(w.screen,'width',{value:390});
 const cfg={wgUserName:account?'TestBot':null,swccgCardImagePilot:{cards:{},thumbs:thumbMap,...(defaultPreference?{defaultPreference}:{}),...(words?{messages:words,settingsPage:false}:{})}};
 Object.defineProperty(w,'localStorage',{value:{getItem(){return guest;},setItem(){throw Error('no writes expected');}}});
 w.mw={config:{get:k=>cfg[k]},loader:{using:()=>Promise.resolve()},Api:function(){this.get=async()=>({query:{userinfo:{options:{'swccg-card-images':account}}}});},hook:()=>({add(){}})};
 const before=dom.serialize();viewer.start(w);await w.swccgCardImages.initialize();
 return {w,doc:w.document,before,dom,close:()=>dom.window.close()};
}
test('helpers: file names from upload URLs, MediaWiki sizing without upscaling, resolver rules',()=>{
 assert.equal(viewer.uploadName(remThumb(200)),'OVS1-01-BoShek-remaster.webp');
 assert.equal(viewer.uploadName('https://swccg.com/wiki/images/1/1d/Han%27s_Pistol.gif'),"Han's_Pistol.gif");
 assert.equal(viewer.uploadName('/wiki/images/VS1-Legacy-pack.png'),'');
 const idx=viewer.thumbIndex(thumbs);const o=idx['OVS1-01-BoShek-remaster.webp'].other;
 assert.equal(viewer.sizedUrl(o,200),`${T}/thumb/1/1d/Holotable-OVS1-BoShek-v17.gif/200px-Holotable-OVS1-BoShek-v17.gif`);
 assert.equal(viewer.sizedUrl(o,400),`${T}/1/1d/Holotable-OVS1-BoShek-v17.gif`,'never asks for a thumbnail wider than the file');
 assert.equal(viewer.sizedUrl({...o,width:0},120),o.url,'unknown size uses the full file');
 assert.equal(viewer.sizedUrl(idx['Holotable-OVS1-BoShek-v17.gif'].other,200),remThumb(200),'WebP thumbnails get the PNG name this wiki serves');
 assert.equal(viewer.sizedUrl({kind:'original',url:`${T}/1/1d/Han%27s_Pistol.gif`,width:350},120),`${T}/thumb/1/1d/Han%27s_Pistol.gif/120px-Han%27s_Pistol.gif`,'encoded names are kept as encoded');
 const found=idx['OVS1-01-BoShek-remaster.webp'];
 assert.equal(viewer.resolveThumb(found,'original','en').kind,'original');
 assert.equal(viewer.resolveThumb(found,'remastered','en'),null,'already the preferred rendition');
 assert.equal(viewer.resolveThumb(found,'original','fr'),null,'other content language');
 assert.equal(viewer.resolveThumb(found,'original','en-GB').kind,'original','regional subtag of the same language');
 assert.equal(viewer.resolveThumb(undefined,'original','en'),null);
 assert.deepEqual(Object.keys(viewer.thumbIndex({x:{language:'en',renditions:[thumbs.boshek.renditions[0]]}})),[],'a single rendition is never a pair');
 assert.equal(viewer.preference(null,'remastered'),'remastered');assert.equal(viewer.preference('original','remastered'),'original');assert.equal(viewer.preference('bad'),'original');
});
test('set-table thumbnail follows the server default (Original) when nothing is saved, at the same size',async()=>{
 const f=await consumerFixture();const img=f.doc.getElementById('t200');
 assert.equal(img.getAttribute('src'),`${T}/thumb/1/1d/Holotable-OVS1-BoShek-v17.gif/200px-Holotable-OVS1-BoShek-v17.gif`);
 assert.equal(img.getAttribute('srcset'),`${T}/thumb/1/1d/Holotable-OVS1-BoShek-v17.gif/300px-Holotable-OVS1-BoShek-v17.gif 1.5x, ${T}/1/1d/Holotable-OVS1-BoShek-v17.gif 2x`);
 assert.equal(img.getAttribute('width'),'200');assert.equal(img.getAttribute('height'),'280');
 assert.equal(img.closest('a').getAttribute('href'),'/wiki/BoShek','link to the card article is kept');
 assert.equal(f.doc.getElementById('t120').getAttribute('src'),`${T}/thumb/1/1d/Holotable-OVS1-BoShek-v17.gif/120px-Holotable-OVS1-BoShek-v17.gif`);
 assert.equal(f.doc.getElementById('cl').getAttribute('data-card-image'),`${T}/1/1d/Holotable-OVS1-BoShek-v17.gif`,'CardLink hover shows the Original');
 assert.ok(f.doc.querySelector('img[src*="VS1O-01-Bo_Shek.png"]'),'slips are not renditions and stay');
 assert.equal(f.doc.querySelector('#outside img').getAttribute('src'),remThumb(200),'images outside article content are untouched');
 assert.equal(f.doc.querySelector('meta[name="viewport"]').content,'width=1120','thumbnail-only pages keep the site viewport');
 assert.equal(f.doc.querySelectorAll('.swccg-card-image-choices, form').length,0,'no buttons beside thumbnails');
 f.close();
});
test('saved Remastered leaves a remaster thumbnail byte-identical; saved Original on a remastered-default site swaps',async()=>{
 const f=await consumerFixture({guest:'remastered'});assert.equal(f.dom.serialize(),f.before,'nothing changes when the page already shows the saved rendition');f.close();
 const g=await consumerFixture({defaultPreference:'remastered'});assert.equal(g.dom.serialize(),g.before,'server default Remastered, nothing saved');g.close();
 const h=await consumerFixture({defaultPreference:'remastered',guest:'original'});assert.match(h.doc.getElementById('t200').getAttribute('src'),/Holotable/);h.close();
});
test('account preference applies to thumbnails and hovers; invalid saved value uses the server default',async()=>{
 const f=await consumerFixture({account:'remastered',guest:'original'});assert.equal(f.doc.getElementById('t200').getAttribute('src'),remThumb(200));f.close();
 const g=await consumerFixture({guest:'corrupt',defaultPreference:'remastered'});assert.equal(g.dom.serialize(),g.before);g.close();
});
test('original thumbnail on the page swaps to the remaster for a Remastered reader',async()=>{
 const og=`<table class="wikitable card-thumbs"><tr><td><a href="/wiki/BoShek"><img id="o" src="${T}/thumb/1/1d/Holotable-OVS1-BoShek-v17.gif/120px-Holotable-OVS1-BoShek-v17.gif" width="120" height="168"></a></td></tr></table>`;
 const f=await consumerFixture({guest:'remastered',body:og});const img=f.doc.getElementById('o');
 assert.equal(img.getAttribute('src'),remThumb(120));assert.equal(img.getAttribute('srcset'),`${remThumb(180)} 1.5x, ${remThumb(240)} 2x`);assert.equal(img.getAttribute('height'),'167');f.close();
});
test('content printed in another language is left as rendered, whatever the interface language',async()=>{
 const f=await consumerFixture({lang:'fr'});assert.equal(f.dom.serialize(),f.before);f.close();
 const g=await consumerFixture({lang:'en',htmlLang:'fr'});assert.match(g.doc.getElementById('t200').getAttribute('src'),/Holotable/,'French interface, English card images');g.close();
 const h=await consumerFixture({body:`<div lang="de">${setTable}</div>`});assert.equal(h.doc.getElementById('t200').getAttribute('src'),remThumb(200),'a German block inside an English page');h.close();
});
test('a failed preferred thumbnail falls back to the rendered one; repeated initialization is idempotent',async()=>{
 const f=await consumerFixture();const img=f.doc.getElementById('t200');
 img.dispatchEvent(new f.w.Event('error'));assert.equal(img.getAttribute('src'),remThumb(200));assert.equal(img.getAttribute('height'),'279');assert.match(img.getAttribute('srcset'),/400px-OVS1/);
 await f.w.swccgCardImages.initialize();viewer.start(f.w);await f.w.swccgCardImages.initialize();assert.equal(img.getAttribute('src'),remThumb(200),'no retry loop after fallback');
 const cl=f.doc.getElementById('cl').getAttribute('data-card-image');await f.w.swccgCardImages.initialize();assert.equal(f.doc.getElementById('cl').getAttribute('data-card-image'),cl);f.close();
});
test('article image rails, unknown files and non-table images are never touched by the thumbnail pass',async()=>{
 const body=`<div class="card-rail"><table><tr><td>${remImg(200,279)}</td></tr></table></div><p>${remImg(200,279)}</p><table><tr><td><img src="${T}/thumb/c/cd/Other.png/200px-Other.png" width="200" height="280"></td></tr></table>`;
 const f=await consumerFixture({body});assert.equal(f.dom.serialize(),f.before);f.close();
});
test('a viewer page with thumbnails swaps its table thumbnails and keeps the article viewer',async()=>{
 const f=await consumerFixture({messages,body:setTable});assert.match(f.doc.getElementById('t200').getAttribute('src'),/Holotable/);f.close();
});
/* work#1980: pages whose first picture is the remastered card */
const leading=`<div class="card-rail">${portrait('remaster.webp')}<div class="card-image-caption">Remastered card</div>${portrait('slip.png')}${portrait('original.gif')}<div class="card-image-note"><span class="swccg-card-image-marker" data-card-image-key="example"></span></div><table class="card-infobox"><caption>Info</caption></table></div>`;
test('a page that leads with the remaster opens on it: card, caption, buttons, slip',async()=>{
 for(const options of [{guest:null},{account:'original'},{account:'remastered'},{blockStorage:true}]){
  const f=await fixture({...options,panel:leading});assert.equal(selected(f),'/images/remaster.webp');
  const order=[...f.doc.querySelector('.card-rail').children].map(e=>e.className.split(' ')[0]||e.tagName);
  assert.deepEqual(order,['swccg-card-image-stage','card-image-caption','swccg-card-image-choices','card-portrait','card-image-note','card-infobox']);
  const slip=f.doc.querySelector('.card-rail > .card-portrait');assert.equal(slip.hidden,false);assert.ok(slip.querySelector('img[src="/images/slip.png"]'));
  const caption=f.doc.querySelector('.card-image-caption');assert.equal(caption.hidden,false);
  button(f,'Original').click();assert.equal(selected(f),'/images/original.gif');assert.equal(caption.hidden,true);assert.equal(slip.hidden,false);
  button(f,'Remastered').click();assert.equal(caption.hidden,false);f.close();
 }
});
test('a guest who saved Original keeps it on a page that leads with the remaster',async()=>{
 const f=await fixture({guest:'original',panel:leading});assert.equal(selected(f),'/images/original.gif');assert.equal(f.doc.querySelector('.card-image-caption').hidden,true);f.close();
});
