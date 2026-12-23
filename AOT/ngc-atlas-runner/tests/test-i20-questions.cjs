// Run against the synthetic single73 archive extracted by audit-synthetic-site.py.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
let browser,p,url;
const errors=[];
before(async()=>{
  assert.ok(process.env.ATLAS_TEST_SITE);
  const dir=path.resolve(process.env.ATLAS_TEST_SITE);
  const entry=JSON.parse(fs.readFileSync(path.join(dir,'DALYCARE_entry.js'),'utf8').split(' = ')[1].trim().slice(0,-1));
  assert.equal(entry.synthetic_validation,true);
  url=pathToFileURL(dir+path.sep).href;
  browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
  p=await browser.newPage({offline:true,serviceWorkers:'block'});
  p.on('pageerror',e=>errors.push(e.message));
  p.setDefaultTimeout(4500);
  await p.route('**/*',r=>{if(r.request().url().startsWith(url))return r.continue();errors.push(r.request().url());return r.abort()});
});
after(async()=>{await browser?.close();assert.deepEqual(errors,[])});
const home=async()=>{await p.goto('about:blank');await p.goto(url+'DALYCARE_atlas.html')};
const ask=async q=>{await home();await p.fill('#research-query',q);await p.press('#research-query','Enter')};
const click=selector=>p.locator(selector).first().click();
const text=async(selector='#workspace')=>p.innerText(selector);
const study=d=>click('[data-study="'+d+'"]');
for(const [d,subject,topic,wrong,right] of [
  ['renal','myeloma creatinine','compare','after','before'],
  ['lyfo','lymphoma infection','infection','before','after']
]){
  test(d+' retains the opposite timing in the topic, study, note and resume',async()=>{
    const q=subject+' '+wrong+' treatment';
    await ask(q);await click('#matches [data-topic="'+topic+'"]');
    assert.match(await text(),/different order/i);
    await study(d);
    const note=await text('#study-note');
    assert.match(note,/different order/i);assert.match(note,new RegExp(wrong+' treatment','i'));
    assert.match(note,new RegExp(right+' treatment','i'));
    assert.doesNotMatch(JSON.stringify(await p.evaluate(()=>history.state))+p.url(),/infection|creatinine/i);
    await p.locator('[data-progress]').nth(1).check();
    await p.locator('[data-check]').last().click();
    assert.match(await text(),/different order/i);
    await click('[data-resume]');
    assert.equal(await text('#study-note'),note);
    assert.ok(await p.locator('[data-progress]').nth(1).isChecked());
    assert.ok(await p.locator('[data-check]').last().evaluate(n=>n===document.activeElement));
    await p.getByRole('button',{name:'Explore',exact:true}).first().click();
    await study(d);assert.doesNotMatch(await text(),/different order/i);
    assert.equal(await p.locator('[data-progress]').nth(1).isChecked(),false,'Do not transfer progress across different questions');
  });
  test(d+' matching cases and direct entry do not trigger a reversal',async()=>{
    await ask(subject+' '+right+' treatment');await click('#matches [data-topic="'+topic+'"]');await study(d);
    assert.doesNotMatch(await text(),/different order/i);
    assert.match(await text('#study-note'),new RegExp('Matched topic.*'+right+' treatment','i'));
    await home();await study(d);assert.doesNotMatch(await text(),/different order|your question|matched topic/i);
  });
}
test('inverted wording and different hospital anchors stay separate',async()=>{
  for(const [q,order] of [['lymphoma treatment after infection',/infection before treatment/i],['myeloma treatment before creatinine',/after treatment/i],['myeloma kreatinin efter behandling',/after treatment/i]]){
    const d=q.startsWith('lymphoma')?'lyfo':'renal';
    await ask(q);await click('#matches [data-topic="'+(d==='lyfo'?'infection':'compare')+'"]');await study(d);
    assert.match(await text('#study-note'),order);
    assert.match(await text('#study-note'),/different order/i);
  }
  await ask('lymphoma infection after discharge');await click('#matches [data-topic=infection]');await study('lyfo');
  assert.match(await text('#study-note'),/after discharge/i);
  assert.match(await text('#study-note'),/different event/i);
});
test('notes state missing roles, evidence sources and the limits of sampling dates',async()=>{
  await home();await study('cll');
  const cll=await text('#study-note');
  assert.match(cll.split('Next reviewer')[0],/no response|response (field|candidate|definition) (is )?(missing|absent|unidentified)/i);
  assert.doesNotMatch(cll,/shared field/i);
  for(const d of ['lyfo','renal']){
    await home();await study(d);
    const note=await text('#study-note');
    assert.match(note,/Primary registry.*RKKP_/);
    assert.match(note,/Other candidate sources.*SP_(?:AlleProvesvar|Laboratorieproever)/i);
    assert.match(note,/samplingdate.*specimen/i);
    assert.match(note,/Administration date.*(missing|unverified|unresolved|unknown|not verified)/i);
    if(d==='lyfo')assert.match(note,/Infection onset.*(missing|unverified|unresolved|unknown|not verified)/i);
  }
});
test('Home opens the exact preview key, keeps unknown keys empty and restores query on Back',async()=>{
  await ask('RKKP_DaMyDa.Reg_Creatinin_mikmoll');await click('[data-exact]');await click('[data-ae-row]');
  const key=await p.locator('.ae-preview code').last().innerText();
  assert.match(key,/^column_profiles\.csv · /);
  for(const q of [key,'registry_field_summaries.csv · RKKP_CLL / Reg_BinetStadium','npu_display_dictionary.csv · NPU04998','sources.csv · RKKP_CLL',key+'x',key.replace('DaMyDa','CLL')]){
    await ask(q);assert.ok(await p.locator('#run-evidence').count(),'Full key should open evidence directly');
    await p.waitForSelector('[data-ae-id=total]');
    const unknown=q.endsWith('x')||q.includes('CLL / Reg_Creatinin');
    assert.equal(await p.locator('[data-ae-row]').count(),unknown?0:1,q);
    assert.doesNotMatch(await text(),/Unmatched field identifiers/i);
    if(!unknown){
      await click('[data-ae-row]');
      assert.equal(await p.locator('.ae-preview code').last().innerText(),q);
    }
    await p.goBack();await p.waitForSelector('#research-query');
    assert.equal(await p.inputValue('#research-query'),q);assert.equal(await p.evaluate(()=>document.activeElement.id),'research-query');
  }
});
