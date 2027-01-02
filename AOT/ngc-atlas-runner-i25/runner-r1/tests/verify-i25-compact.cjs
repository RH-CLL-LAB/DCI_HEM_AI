// Check the local reader in an offline context at ordinary and doubled text size.
'use strict';
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const assert=require('node:assert/strict'),{chromium}=require('playwright');
const root=fs.realpathSync(process.argv[2]);
const catalog=JSON.parse(fs.readFileSync(path.join(root,'metadata/catalog.json'),'utf8'));
assert.equal(catalog.synthetic_validation,true);
const url=pathToFileURL(path.join(root,'DALYCARE_atlas.html')).href;
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,
   args:['--disable-background-networking','--disable-sync','--no-first-run','--disable-extensions','--disable-component-update']});
 try{
   const p=await browser.newPage({offline:true,serviceWorkers:'block'});
   const errors=[];
   p.on('pageerror',e=>errors.push(e.message));
   p.on('request',r=>{if(!r.url().startsWith(pathToFileURL(root+path.sep).href))errors.push('nonlocal request')});
   for(const width of [320,360,400,480]){
     for(const scale of ['100%','200%']){
       await p.setViewportSize({width,height:820});
       await p.goto('about:blank');await p.goto(url);
       await p.locator('#research-query').waitFor();
       await p.evaluate(s=>document.documentElement.style.fontSize=s,scale);
       await p.evaluate(()=>document.fonts.ready);
       const m=await p.evaluate(()=>{
         const box=document.querySelector('#research-query').getBoundingClientRect();
         const targets=[...document.querySelectorAll('nav a,.ws-details summary')].map(e=>e.getBoundingClientRect());
         return {width:document.documentElement.scrollWidth,bottom:box.bottom,top:box.top,
          size:parseFloat(getComputedStyle(document.querySelector('#research-query')).fontSize),
          min:Math.min(...targets.map(b=>b.height)),count:targets.length};
       });
       assert(m.width<=width&&m.top>0&&m.bottom<=820&&m.min>=44&&m.count>=5,JSON.stringify({width,scale,m}));
       assert(m.size>=(scale==='200%'?32:16));
       await p.keyboard.press('Tab');await p.keyboard.press('Enter');await p.keyboard.press('Tab');
       assert.equal(await p.evaluate(()=>document.activeElement.id),'research-query');
       if(width===320&&scale==='200%')console.log('320px double text, input bottom',Math.ceil(m.bottom),'minimum nav height',m.min);
     }
   }
   assert.deepEqual(errors,[]);
   console.log('PASS 8 offline viewport and keyboard checks');
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
