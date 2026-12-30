// Use a freshly generated, file-backed single73 test export. Never open production data.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=process.env.ATLAS_TEST_SITE;
let browser,page;
const errors=[];
before(async()=>{
  assert.ok(root,'Set ATLAS_TEST_SITE to a synthetic single73 site.');
  const raw=fs.readFileSync(path.join(root,'DALYCARE_entry.js'),'utf8');
  assert.equal(JSON.parse(raw.split(' = ')[1].trim().slice(0,-1)).synthetic_validation,true);
  browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
  page=await browser.newPage({offline:true,serviceWorkers:'block'});
  page.setDefaultTimeout(5000);
  page.on('pageerror',err=>errors.push(String(err)));
  page.on('request',req=>{if(!req.url().startsWith(pathToFileURL(path.resolve(root)+path.sep).href)) errors.push(req.url())});
});
after(async()=>{if(browser)await browser.close();assert.deepEqual(errors,[])});
const home=async()=>{await page.goto('about:blank');await page.goto(pathToFileURL(path.join(root,'DALYCARE_atlas.html')).href);assert.equal(await page.locator('#research-query').count(),1,'Generated Home must contain the research workspace')};
const visible=()=>page.locator('#workspace').innerText();
const open=async selector=>page.locator(selector).first().click();
const ask=async q=>{await page.fill('#research-query',q);await page.press('#research-query','Enter');await page.waitForSelector('[data-view="results"]');assert.ok(!page.url().includes(encodeURIComponent(q)))};
test('offline entry, clinical questions and search scope',async()=>{
  await home();assert.match(await page.innerText('#entry-status'),/SYNTHETIC/);
  assert.equal(await page.locator('[data-topic]').count(),22);
  for(const [q,match] of [
    ['lymphoma infections after treatment',/infection after treatment/i],
    ['CLL response after treatment',/response/i],
    ['time from diagnosis to treatment',/diagnosis date/i],
    ['myeloma creatinine before first dose',/administration/i],
    ['første behandling',/treatment/i],
    ['kidney tests during hospital admission',/admission/i],
    ['prescriptions',/prescriptions/i],['cause of death',/cause of death/i]
  ]){
    await ask(q);assert.match(await page.innerText('#matches'),match);
    await page.goBack();await page.waitForSelector('#research-query');
    assert.equal(await page.inputValue('#research-query'),q);
  }
  await ask('lymphoma infection before treatment');
  assert.doesNotMatch(await page.innerText('#matches'),/infection after treatment/i);
  for (const [q,match,wrong] of [
    ['lymphoma treatment after infection',/after infection/i,/infection after treatment/i],
    ['admission after treatment',/after treatment/i,/after admission/i],
    ['discharge before diagnosis',/before diagnosis/i,/before discharge/i],
    ['after diagnosis, treatment begins',/Diagnosis → treatment/,/Treatment → diagnosis/],
    ['CLL 2024',/RKKP_CLL · 2024/,/all years/],
    ['creatinine between 2020 and 2023',/all years/,/· 2020/],
    ['kreatinin før behandling',/before treatment/i,/after treatment/i]
  ]){
    await home();await ask(q);const components=await page.innerText('#matches');
    assert.match(components,match);assert.doesNotMatch(components,wrong);
  }
  await home();await open('button[aria-pressed=false]');await ask('infection after treatment');
  assert.doesNotMatch(await page.innerText('#matches'),/Lymphoma · Infection after treatment/);
  await home();await ask('first dose cancelled');assert.match(await visible(),/no supported match/i);
  await home();await ask('CLL without treatment');assert.match(await visible(),/no supported match/i);
});
test('all studies retain progress, reviewer and exact focus through a topic',async()=>{
  for(const id of ['cll','renal','lyfo']){
    await home();await open('[data-study="'+id+'"]');
    const boxes=page.locator('#workspace input[type=checkbox]');
    const labels=await boxes.evaluateAll(els=>els.map(el=>el.labels[0].textContent));
    assert.ok(labels.length>=4);assert.equal(new Set(labels).size,labels.length);
    await boxes.nth(1).check();await boxes.nth(3).check();
    const evidence=await page.innerText('#study-note');assert.match(evidence,/review/i);
    await page.locator('[data-check]').nth(1).press('Enter');await open('[data-resume]');
    assert.equal(await boxes.nth(1).isChecked(),true);assert.equal(await boxes.nth(3).isChecked(),true);
    assert.ok(await page.locator('[data-check]').nth(1).evaluate(n=>n===document.activeElement));
    assert.equal(await page.innerText('#study-note'),evidence);
  }
});
test('qualified field, source mismatch, reference code and linkage scope',async()=>{
  await home();await ask('RKKP_DaMyDa.Reg_Creatinin_mikmoll');
  await open('[data-exact]');await page.waitForSelector('#run-evidence:not(:empty)');
  await page.waitForSelector('[data-ae-row]');await open('[data-ae-row]');
  await page.waitForSelector('.ae-preview');assert.match(await page.innerText('.ae-preview'),/Reg_Creatinin_mikmoll/);
  assert.match(await page.innerText('.ae-preview'),/20 source records/);
  await home();await ask('RKKP_DaMyDa.Reg_Creatinin_mikmoll and RKKP_CLL.noSuch');
  assert.match(await visible(),/unmatched/i);assert.equal(await page.locator('[data-exact]').count(),1);
  await home();await ask('NPU04998');await open('[data-code]');await page.waitForSelector('#run-evidence:not(:empty)');
  await page.waitForSelector('[data-ae-row]');assert.match(await page.innerText('#run-evidence'),/NPU04998/);
  assert.match(await page.innerText('#run-evidence'),/Reference only/i);
  await home();await ask('shared people after 2020');await open('[data-linkage]');
  assert.match(await visible(),/custodian/i);assert.match(await visible(),/join/i);
  await page.reload();assert.match(await visible(),/expired/i);assert.ok(await page.locator('#workspace h1').evaluate(n=>n===document.activeElement));
});
test('mobile keyboard, magnification and identity check',async()=>{
  await page.setViewportSize({width:320,height:820});await home();
  await page.evaluate(()=>document.documentElement.style.fontSize='200%');
  assert.ok(await page.locator('#research-query').evaluate(el=>el.getBoundingClientRect().bottom<=innerHeight),'Search visible before scrolling');
  const widths=await page.locator('.ws-meter').evaluateAll(ns=>ns.map(n=>n.getBoundingClientRect().width));
  assert.ok(widths.length>=3&&widths.every(w=>w>0),'Indexed-field comparisons fit at large text');
  await page.keyboard.press('Tab');await page.keyboard.press('Enter');await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(()=>document.activeElement.id),'research-query');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.fill('#research-query','imaging');await page.press('#research-query','Enter');
  await page.keyboard.press('Tab');await page.keyboard.press('Enter');
  assert.match(await page.innerText('#workspace h1'),/imaging/i);
  assert.ok(await page.evaluate(()=>document.activeElement.getBoundingClientRect().top<innerHeight));
  await home();await page.evaluate(()=>window.DALYCARE_SEARCH.build_id='mismatched');
  await ask('Reg_Creatinin_mikmoll');assert.match(await visible(),/different build|cannot verify/i);
  assert.equal(await page.locator('[data-exact]').count(),0);
});
