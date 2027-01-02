'use strict';
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const assert=require('node:assert/strict'),{createHash}=require('node:crypto'),{chromium}=require('playwright');
const root=path.resolve(__dirname,'../../reference-reader');
const local=name=>path.join(root,name);
const manifest=JSON.parse(fs.readFileSync(local('manifest.json')));
assert.equal(manifest.pack,'c0c6961d42152848b63ee83ae6b5bd9698415df73c77a28d12e34c66a8da156a');
for(const [name,sum] of Object.entries(manifest.files)){
  assert.equal(createHash('sha256').update(fs.readFileSync(local(name))).digest('hex'),sum);
}
assert(manifest.max_exact<=524288);
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run','--disable-extensions','--disable-component-update']});
 try{
  const c=await browser.newContext({offline:true});
  const p=await c.newPage(), requests=[], errors=[];
  p.setDefaultTimeout(7500);
  p.on('request',req=>requests.push(req.url()));
  p.on('pageerror',err=>errors.push(err.message));
  p.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text().slice(0,120))});
  await p.goto(pathToFileURL(local('index.html')).href);
  assert.equal(requests.length,3);
  const out=()=>p.locator('#output').innerText();
  const status=async expected=>{
    await p.locator('#status').filter({hasText:expected}).waitFor();
    assert.deepEqual(errors,[]);
  };
  const lookup=async (term,expected,day='')=>{
    await p.fill('#query',term);
    if(await p.isVisible('#date'))await p.fill('#date',day);
    await p.click('#find');await status(expected);
  };
  await p.click('[data-code="NPU03899"]');await status('1 entry');
  assert.match(await out(),/pmol\/L/);assert.equal(requests.length,4);
  await lookup('NPU19763','1 entry');assert.match(await out(),/µg\/L/);
  await lookup('NPU63013','Retired');assert.equal(await out(),'');
  await lookup('NPU26944','1 entry');assert.match(await out(),/On hold/);
  await lookup('NPU3300','1 entry');assert.match(await out(),/Four digits/);
  await lookup('NPU03300','1 entry');assert.doesNotMatch(await out(),/Four digits/);
  await lookup('NPU03899 ','No exact');
  await lookup('npu03899','No exact');
  await p.selectOption('#mode','text');await lookup('ferritin','text search');
  assert.match((await out()).toLowerCase(),/ferritin/);
  await p.click('[data-code="F01051"]');await status('3 entries');
  await lookup('F01051','1 entry','2015-09-30');assert.match(await out(),/2010-01-01/);
  await lookup('F01051','1 entry','2015-10-01');assert.match(await out(),/2015-10-01/);
  await lookup('M48820','No published interval','1980-12-18');
  await lookup('Æ00010','history only');assert.match(await out(),/Æ00010/);
  await lookup('FE14K0','history only');assert.match(await out(),/On hold/);
  await lookup('123037004','No exact');assert.equal(await out(),'');
  await p.selectOption('#mode','text');await lookup('fibrose','text search');
  assert.match((await out()).toLowerCase(),/fibrose/);
  assert.equal(new Set(requests.filter(u=>u.includes('/data/'))).size,128);
  await p.setViewportSize({width:320,height:680});
  await p.click('[data-code="NPU03899"]');await status('1 entry');
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'horizontal overflow');
  assert(requests.every(u=>u.startsWith('file:')));assert.deepEqual(errors,[]);
  console.log('Offline Chrome passed. All 128 partitions, both classifications, periods, gaps, held records, mobile and no network.');
 } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
