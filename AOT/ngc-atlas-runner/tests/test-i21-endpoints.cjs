// Run with ATLAS_TEST_SITE set to an extracted synthetic single73 site.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
let browser,p,url;
const errors=[];
before(async()=>{
  assert.ok(process.env.ATLAS_TEST_SITE);
  const root=fs.realpathSync(process.env.ATLAS_TEST_SITE);
  const meta=JSON.parse(fs.readFileSync(path.join(root,'DALYCARE_entry.js'),'utf8').split(' = ')[1].trim().slice(0,-1));
  assert.equal(meta.synthetic_validation,true);
  url=pathToFileURL(root+path.sep).href;
  browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
  p=await browser.newPage({offline:true,serviceWorkers:'block'});p.setDefaultTimeout(6000);
  p.on('pageerror',e=>errors.push(e.message));
  await p.route('**/*',r=>{if(r.request().url().startsWith(url))return r.continue();errors.push(r.request().url());return r.abort()});
});
after(async()=>{await browser?.close();assert.deepEqual(errors,[])});
const home=async()=>{await p.goto('about:blank');await p.goto(url+'DALYCARE_atlas.html')};
const ask=async q=>{await p.fill('#research-query',q);await p.press('#research-query','Enter')};
const choose=selector=>p.locator(selector).first().click();
const note=()=>p.innerText('#study-note');
const openStudy=async(t,d)=>{await choose('#matches [data-topic="'+t+'"]');await choose('[data-study="'+d+'"]');return note()};
const limits=text=>{
  assert.doesNotMatch(text,/your question/i);
  assert.match(text,/endpoint.*window.*(not evaluated|unresolved|not assessed)/i);
  assert.match(text,/feasibility unresolved/i);
};
for(const q of [
  'lymphoma infection-free after treatment',
  'lymphoma infection free after treatment',
  'lymphoma infection-free survival after treatment',
  'lymphoma infection‑free for 30 days after treatment',
  'lymphoma free of infections after treatment',
  'lymphoma absence of infection after treatment',
  'lymfom infektionsfri efter behandling'
]){
  test('Unsupported endpoint stops before a positive event · '+q,async()=>{
    await home();await ask(q);
    const result=await p.innerText('#matches');
    assert.match(result,/no supported match/i);
    assert.match(result,/endpoint/i);
    assert.doesNotMatch(result,/infection after treatment/i);
    assert.equal(await p.locator('#matches [data-topic],#matches [data-study]').count(),0);
    assert.equal(await p.inputValue('#research-query'),q);
  });
}
test('Existing exclusions still stop and editing to a positive search works',async()=>{
  await home();
  for(const q of ['lymphoma without infection after treatment','lymphoma no infection after treatment','first dose cancelled']){
    await ask(q);assert.match(await p.innerText('#matches'),/no supported match/i);
  }
  await ask('lymphoma infections after treatment');
  const text=await openStudy('timing','lyfo');
  assert.match(text,/Matched topic · Infection after treatment/i);limits(text);
  assert.doesNotMatch(text,/different order/i);
});
test('A subtype name does not negate an infection query',async()=>{
  await home();await ask('non-Hodgkin lymphoma infection after treatment');
  assert.match(await p.innerText('#matches'),/Lymphoma · Infection after treatment/i);
  const text=await openStudy('infection','lyfo');limits(text);
  assert.match(text,/Matched topic · Infection after treatment/i);
  assert.doesNotMatch(text,/Hodgkin/i);
});
test('Window, specimen and treatment-line qualifiers do not become verified criteria',async()=>{
  for(const [q,topic,d] of [
    ['myeloma serum creatinine within 14 days before first treatment','compare','renal'],
    ['CLL time to second-line treatment','treatment','cll'],
    ['lymphoma infection within 7 days after treatment','infection','lyfo']
  ]){
    await home();await ask(q+' orbitMarker');
    const text=await openStudy(topic,d);limits(text);
    assert.match(text,/treatment line/i);
    assert.doesNotMatch(text+p.url()+JSON.stringify(await p.evaluate(()=>history.state)),/orbitMarker|14 days|7 days/i);
    assert.match(await p.innerText('#workspace'),/orbitMarker/);
    await choose('[data-check]');await choose('[data-resume]');assert.equal(await note(),text);
  }
});
test('Positive timing and an opposite example remain distinct, including on narrow screens',async()=>{
  await p.setViewportSize({width:320,height:820});
  try{
    await home();await p.evaluate(()=>document.documentElement.style.fontSize='200%');
    await ask('lymphoma infection-free after treatment');
    assert.match(await p.innerText('#matches'),/no supported match/i);
    await ask('lymphoma infection before treatment');
    const text=await openStudy('infection','lyfo');
    assert.match(text,/Matched topic · Infection before treatment/i);assert.match(text,/different order/i);limits(text);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await p.goBack();await p.waitForSelector('[data-study=lyfo]');
    await p.goBack();await p.waitForSelector('#matches');
    assert.equal(await p.inputValue('#research-query'),'lymphoma infection before treatment');
    await p.goBack();await p.waitForSelector('#matches');
    assert.match(await p.innerText('#matches'),/no supported match/i);
  }finally{await p.setViewportSize({width:1280,height:800})}
});
test('Direct study remains a fixed example with no search context',async()=>{
  await home();await choose('[data-study=lyfo]');
  assert.doesNotMatch(await note(),/matched topic|your question|search limits|different order/i);
});
test('An unfamiliar clause cannot be handed off as the simple positive example',async()=>{
  await home();await ask('lymphoma infection after treatment');
  const positive=await openStudy('timing','lyfo');
  for(const clause of ['patients who never had an infection','infection ruled out','patients who avoided infection','patients who escaped infection','infection or death','infection confirmed by blood culture']){
    await home();await ask('lymphoma '+clause+' after treatment');
    const hits=await p.innerText('#matches');
    assert.doesNotMatch(hits,/lymphoma · infection after treatment/i);
    assert.match(hits,/endpoint unresolved/i);
    await choose('#matches [data-topic=infection]');
    assert.match(await p.innerText('#workspace'),/endpoint unresolved/i);
    await choose('[data-topic=treatment]');
    await choose('[data-study=lyfo]');
    const text=await note();limits(text);
    assert.notEqual(text,positive);assert.match(text,/^endpoint unresolved.*present.*absent/i);
    assert.doesNotMatch(text,/matched topic · infection after treatment/i);
    assert.match(text,/timing clue · after treatment/i);
    assert.ok(!text.includes(clause),'Never carry an unrecognized clause into a portable note');
    await choose('[data-check]');await choose('[data-resume]');assert.equal(await note(),text);
  }
});
test('A qualified reverse sequence keeps timing separate from an uncertain endpoint',async()=>{
  await home();await ask('lymphoma patients with suspected infection before second line therapy');
  const text=await openStudy('infection','lyfo');
  assert.match(text,/^endpoint unresolved/i);assert.match(text,/timing clue · before treatment/i);
  assert.match(text,/different order/i);limits(text);
});
