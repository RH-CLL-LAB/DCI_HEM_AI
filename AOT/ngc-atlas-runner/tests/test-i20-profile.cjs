'use strict';
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=process.env.ATLAS_TEST_SITE;
let browser,page,base;
const errors=[];
before(async()=>{
  assert.ok(root,'Set ATLAS_TEST_SITE to a synthetic runner site');
  const raw=fs.readFileSync(path.join(root,'DALYCARE_entry.js'),'utf8');
  assert.equal(JSON.parse(raw.split(' = ')[1].trim().slice(0,-1)).synthetic_validation,true);
  base=pathToFileURL(path.resolve(root)+path.sep).href;
  browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
  page=await browser.newPage({offline:true,serviceWorkers:'block'});
  page.context().setDefaultTimeout(4500);
  page.context().on('request',req=>{if(!req.url().startsWith(base))errors.push(req.url());});
  page.context().on('weberror',err=>errors.push(String(err.error())));
});
after(async()=>{if(browser)await browser.close();assert.deepEqual(errors,[]);});
const answer=tab=>tab.locator('#detail-content [data-primary-answer]').first().innerText();
async function direct(exact,table){
  const [source,field]=exact.split('.');
  await page.goto(base+'DALYCARE_outputs.html?'+new URLSearchParams({source,field,...(table?{table}:{})}));
  const text=await answer(page);
  assert.ok(text.includes(exact),text);
  return text;
}
async function preview(exact){
  await page.goto('about:blank');
  await page.goto(base+'DALYCARE_atlas.html');
  await page.fill('#research-query',exact);
  await page.press('#research-query','Enter');
  await page.locator('[data-exact]').first().click();
  await page.locator('[data-ae-row]').first().click();
  const panel=page.locator('.ae-preview');
  await panel.waitFor();
  return panel;
}
const weight='RKKP_DaMyDa.Reg_Vaegt';
test('explicit record profiles retain counts and do not load registry data',async()=>{
  for(const field of [weight,'RKKP_CLL.Reg_BinetStadium','RKKP_DaMyDa.Reg_Creatinin_mikmoll']){
    const text=await direct(field,'column_profiles');
    assert.match(text,/Available source records\s*20\s*Missing source records\s*0/i);
    assert.doesNotMatch(text,/distinct people assessed/i);
    if(field.endsWith('Reg_Creatinin_mikmoll')){
      assert.match(text,/withheld.*nearly unique/i);
      assert.doesNotMatch(text,/median|quartile|approximate mean/i);
    }
    assert.deepEqual(await page.evaluate(()=>performance.getEntriesByType('resource').filter(r=>r.name.includes('registry_field_summaries')).map(r=>r.name)),[]);
  }
});
test('registered and legacy untyped addresses preserve their independent assessments',async()=>{
  for(const table of ['registry_field_summaries',null]){
    const text=await direct(weight,table);
    assert.match(text,/stored unit:\s*unverified/i);
    assert.doesNotMatch(text,/Available source records/);
  }
  assert.match(await direct('RKKP_DaMyDa.Reg_Haemoglobin','registry_field_summaries'),/20 distinct people/);
  assert.match(await direct('RKKP_CLL.Reg_BinetStadium','registry_field_summaries'),/person.(key|linkage)/i);
  assert.match(await direct('RKKP_DaMyDa.Reg_Creatinin_mmoll','registry_field_summaries'),/absent|not present|not found/i);
});
test('absent field cannot be replaced by an assessment or a zero-valued profile',async()=>{
  await page.goto(base+'DALYCARE_outputs.html?table=column_profiles&source=RKKP_DaMyDa&field=Reg_Creatinin_mmoll');
  assert.match(await page.locator('#detail-content [role=alert]').innerText(),/could not verify/i);
  assert.equal(await page.locator('#detail-content [data-primary-answer]').count(),0);
  assert.match(await direct('RKKP_LYFO.Reg_Stadium','column_profiles'),/Available source records\s*0\s*Missing source records\s*40/i);
});
test('field preview offers distinct actions and keeps exact field context across both tabs',async()=>{
  const panel=await preview(weight);
  for(const [role,table,expected] of [
    ['Record profile','column_profiles',/Available source records\s*20/i],
    ['Registry assessment','registry_field_summaries',/stored unit:\s*unverified/i]
  ]){
    const link=panel.getByRole('link',{name:role+' · '+weight+' (new tab)',exact:true});
    assert.equal(await link.count(),1);
    const [tab]=await Promise.all([page.waitForEvent('popup'),link.click()]);
    const detail=await answer(tab);
    assert.equal(new URL(tab.url()).searchParams.get('table'),table);
    assert.ok(detail.includes(weight));assert.match(detail,expected);
    await tab.close();
    assert.match(await panel.innerText(),/20 source records/);
  }
});
test('a nonregistry profile does not invent an assessment',async()=>{
  const panel=await preview('SP_PatientInfo.weight_in_kg');
  assert.equal(await panel.locator('[href*="table=registry_field_summaries"]').count(),0);
  assert.equal(await panel.locator('[href*="table=column_profiles"]').count(),1);
});
