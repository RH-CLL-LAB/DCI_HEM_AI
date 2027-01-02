'use strict';
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL,fileURLToPath}=require('node:url');
const assert=require('node:assert/strict'),{chromium}=require('playwright');
const root=fs.realpathSync(process.argv[2]);
const read=file=>JSON.parse(fs.readFileSync(path.join(root,file),'utf8'));
const manifest=read('public-manifest.json'),catalog=read('metadata/catalog.json');
assert.equal(catalog.synthetic_validation,true);
assert.equal(manifest.build_id,catalog.build_id);
const project=manifest.display_reference.pack==='55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae';
if(!project)assert.equal(manifest.display_reference.pack,'9d24eb6b41d7dba776d46faf467e3a132a4cc76769a6ad46a6ce760c6f83b8a2');
assert.equal(manifest.display_reference.observation,'not_collected');
const entry=pathToFileURL(path.join(root,'DALYCARE_atlas.html')).href;
const route=pathToFileURL(path.join(root,'DALYCARE_clinical.html')).href;
const budget=read('loading-budget.json').routes;
const quote=budget.find(r=>r.route==='home with embedded exact definition').bytes;
assert(budget.every(r=>r.bytes<=524288));
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run','--disable-extensions','--disable-component-update']});
 try{
  const c=await browser.newContext({offline:true});
  const p=await c.newPage(), requests=[], errors=[];
  // Cold full-text lookup verifies 64 local files, which can exceed 9s on a busy disk.
  p.setDefaultTimeout(45000);
  p.on('request',req=>requests.push(req.url()));
  p.on('pageerror',err=>errors.push(err.message));
  p.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text().slice(0,120))});
  // Reload intentionally expires opaque workspace history. Start each independent case at a new entry.
  const homepage=async()=>{if(p.url()!=='about:blank')await p.goto('about:blank');await p.goto(entry);await p.locator('#research-query').waitFor()};
  const ask=async code=>{await p.fill('#research-query',code);await p.press('#research-query','Enter')};
  const frame=p.frameLocator('iframe.ws-reference');
  const embedded=async (code,expect)=>{
    await homepage();await ask(code);
    await frame.locator('#output article').first().waitFor();
    assert.match(await frame.locator('#output').innerText(),expect);
    assert.deepEqual(errors,[]);
  };
  await embedded('NPU26944',/diphosphate/);
  const bytes=requests.reduce((sum,url)=>sum+fs.statSync(fileURLToPath(url)).size,0);
  assert(bytes<=quote,'Exact route exceeds declared bytes '+bytes+' / '+quote);
  assert.equal(requests.filter(u=>u.includes('/reference/data/')).length,1);
  await p.getByText('Open full reference',{exact:true}).click();
  await p.locator('#output article').waitFor();
  assert.match(await p.locator('#output').innerText(),/Current snapshot only/i);
  await p.locator('nav a').first().click();await p.locator('#research-query').waitFor();
  if(project){
    await embedded('FE14K0',/CSF1R mutation ikke påvist/);
    const marked=await frame.locator('#output').innerText();
    assert.doesNotMatch(marked,/CEBPA/);assert.match(marked,/project-confirmed/i);
  }else{
    await embedded('FE14K0',/withheld pending/);
    assert.doesNotMatch(await frame.locator('#output').innerText(),/CSF1R|CEBPA/);
  }
  await embedded('FE13M0',/CEBPA mutation ikke påvist/);
  assert.doesNotMatch(await frame.locator('#output').innerText(),/CSF1R/);
  await embedded('M93969',/Fusion positivity/);
  const pair=await frame.locator('#output').innerText();
  assert.match(pair,/Kodetekst/);assert.match(pair,/Fuldtekst/);
  await embedded('M98662',/Incomplete remission/);
  assert.equal(await frame.locator('#output article').count(),5);
  await p.locator('#i25-terminology').click();
  await p.locator('#status').filter({hasText:project?'46,359':'46,358'}).waitFor();
  if(project){
    for(const [gene,code] of [['CSF1R','FE14K0'],['CEBPA','FE13M0']]){
      await p.click('[data-code="'+code+'"]');
      await p.locator('#output article').filter({hasText:gene+' mutation ikke påvist'}).waitFor();
      await p.selectOption('#mode','text');
      await p.fill('#query',gene+' mutation ikke påvist');await p.click('#find');
      await p.locator('#status').filter({hasText:'text search'}).waitFor();
      const hits=await p.locator('#output article code').allTextContents();
      assert.deepEqual(hits,[code],gene+' reverse lookup failed '+hits);
    }
  }
  await p.click('[data-code="M93969"]');await p.locator('#output article').waitFor();
  await p.fill('#query','M98662');await p.fill('#date','2017-01-01');await p.click('#find');
  await p.locator('#output').filter({hasText:'11103'}).waitFor();
  assert.equal(await p.locator('#output article').count(),1);
  await p.fill('#query','M48820');await p.fill('#date','1980-12-18');await p.click('#find');
  await p.locator('#status').filter({hasText:'No published interval'}).waitFor();
  await p.selectOption('#mode','text');await p.fill('#query','fibrose');await p.click('#find');
  await p.locator('#status').filter({hasText:'text search'}).waitFor();
  assert.match((await p.locator('#output').innerText()).toLowerCase(),/fibrose/);
  await p.selectOption('#system','IFCC-NPU');await p.fill('#query','ferritin');await p.click('#find');
  await p.locator('#status').filter({hasText:'text search'}).waitFor();
  assert.match((await p.locator('#output').innerText()).toLowerCase(),/ferritin/);
  assert.equal(new Set(requests.filter(u=>u.includes('/reference/data/'))).size,128);
  await p.goto(route+'#laboratory/lab-npu?q=NPU26944&item=NPU26944');
  const bridge=p.locator('#i25-terms-panel a');
  await bridge.waitFor();
  assert.match(await bridge.getAttribute('href'),/IFCC-NPU&code=NPU26944$/);
  await bridge.click();await p.locator('#output article').waitFor();
  assert.match(await p.locator('#output').innerText(),/diphosphate/);
  await p.goto(route+'#laboratory/lab-pathology');
  await bridge.waitFor();
  assert.match(await bridge.getAttribute('href'),/system=DK-PATO/);
  await bridge.click();await p.locator('#date').waitFor();
  await p.setViewportSize({width:320,height:680});
  await embedded('Æ00010',/Æ00010/);
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Mobile overflow');
  assert(requests.every(u=>u.startsWith('file:')));assert.deepEqual(errors,[]);
  console.log('PASS integrated home, clinical links, history,',project?'marker pairs in both directions,':'hold,','Unicode, 128 local sections, mobile. Cold exact bytes',bytes,'limit',quote);
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
