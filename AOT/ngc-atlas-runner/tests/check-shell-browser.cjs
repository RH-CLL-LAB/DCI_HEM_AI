// Optional headless browser checks. Run after
// python tests/generate-screened-site.py .artifact-temp/shell-synthetic-only
// node --test tests/check-shell-browser.cjs
// Uses a local Playwright installation and Chrome. No server or network.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../.artifact-temp/shell-synthetic-only');
const url=pathToFileURL(root+'/').href;
let browser,page;
const errors=[];
before(async()=>{
 const directory=JSON.parse(fs.readFileSync(path.join(root,'DALYCARE_directory.js'),'utf8').split(' = ')[1].trim().slice(0,-1));
 assert.equal(directory.synthetic_validation,true);
 assert.equal(directory.run_id,'SYNTHETIC_E1_MODULE_VALIDATION');
 browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
 page=await browser.newPage({offline:true,serviceWorkers:'block'});
 page.setDefaultTimeout(4000);
 page.on('pageerror',err=>errors.push(String(err)));
 await page.route('**/*',r=>{if(r.request().url().startsWith(url))return r.continue();errors.push('Unexpected request');return r.abort();});
});
after(async()=>{await browser?.close();assert.deepEqual(errors,[]);});
const query=s=>page.locator(s);
const ready=()=>page.waitForFunction(()=>document.documentElement.dataset.atlasReady&& !/^Loading|^Searching/.test(document.querySelector('#load-state').textContent));
async function open(route,width=1280,size=100){
 await page.setViewportSize({width,height:820});
 await page.goto(url+route);
 await ready();
 await page.evaluate(size=>document.documentElement.style.fontSize=size+'%',size);
}
async function reveal(loc){
 const summary=loc.locator('xpath=ancestor::details[1]/summary');
 if(await summary.count()&&!await summary.evaluate(n=>n.parentElement.open))await summary.press('Enter');
}
async function focused(loc){
 await loc.and(query(':focus')).waitFor();
 const box=await loc.boundingBox();
 assert.ok(box.y>=0&&box.y+box.height<=820,JSON.stringify(box));
}
const cleanAddress=async term=>assert.ok(!decodeURIComponent(await page.evaluate(()=>JSON.stringify([history.state,location.href]))).includes(term),'Typed search leaked into address or history state');
const search=queryText=>query('#search-query').fill(queryText);
const launch='#topic-fields a[href*="field=exact_field_2159"]';
const back='#field-return-link';
test('A topic names the actual domain and does not present unrelated sources as verified mappings',async()=>{
 for(const [route,title] of [['laboratory/lab-microbiology',/Microbiology/i],['clinical/clinical-admissions',/Admissions/i],['laboratory/lab-pathology',/Pathology/i],['registries/reg-cll',/CLL/i]]){
  await open('DALYCARE_clinical.html#'+route);
  assert.match(await query('h1').innerText(),title);
  assert.match(await page.title(),title);
 }
});
test('An evidence family with no output has a reason and no misleading download',async()=>{
 await open('DALYCARE_outputs.html?table=lab_npu_code_coverage');
 const content=query('#detail-content');
 assert.match(await content.innerText(),/not produced|not supplied|unavailable/i);
 assert.equal(await content.locator('a[download]').count(),0);
 assert.doesNotMatch(await content.innerText(),/0 matching/);
});
test('Mismatched exact identity is rejected before profile loading',async()=>{
 await open('DALYCARE_outputs.html?table=column_profiles&source=Synthetic_Source_21&field=exact_field_20');
 assert.match(await query('#detail-content').innerText(),/could not verify|not listed|unrecognised|unknown field/i);
 assert.equal(await query('#detail-content a[download]').count(),0);
 assert.equal(await page.evaluate(()=>performance.getEntriesByType('resource').filter(r=>r.name.includes('output-shards')).length),0);
});
test('A paged fields list survives exact evidence, definition and keyboard Back at large text',async()=>{
 for(const [width,size] of [[320,200],[390,100],[1280,100]]){
  await open('DALYCARE_outputs.html?view=fields&source=Synthetic_Source_21',width,size);
  const skip=page.getByRole('link',{name:/Skip to evidence/});
  assert.equal(await skip.count(),1);
  await skip.press('Enter');
  await page.keyboard.press('Tab');
  await focused(query('#topic-fields a').first());
  await query('#topic-fields [data-more-fields]').press('Enter');
  const a=query(launch);
  await a.press('Enter');
  await query('#detail-content [data-primary-answer]').waitFor();
  await focused(query(back));
  assert.match(await query('#detail-content').innerText(),/Synthetic_Source_21\.exact_field_2159/);
  assert.match(await query('#detail-content').innerText(),/Withheld/);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  const mapping=query('#detail-content a[href*="table=semantic_dictionary"]').first();
  await mapping.press('Enter');
  await query('#detail-content [data-primary-answer]').waitFor();
  await page.goBack();
  await focused(mapping);
  await query(back).press('Enter');
  await focused(a);
  await page.keyboard.press('Tab');
  await focused(query('#topic-fields a[href*="field=exact_field_2160"]'));
  await query('#topic-fields [data-previous-fields]').press('Enter');
  assert.equal(await query('#topic-fields a[href*="field=exact_field_2100"]').count(),1);
 }
});
test('Registry source and topic must agree, and an unknown theme cannot select disease sites',async()=>{
 for(const path of ['registries/reg-cll?source=RKKP_LYFO','registries/reg-lyfo?theme=typo']){
  await open('DALYCARE_clinical.html#'+path);
  assert.equal(await query('#detail-content [data-primary-answer]').count(),0);
  assert.match(await query('#load-state').innerText(),/unrecognised|does not match|could not verify/i);
 }
});
test('A direct source view shows the start of the task even at 320 pixels with doubled text',async()=>{
 await open('DALYCARE_outputs.html?view=fields&source=Synthetic_Source_21',320,200);
 const nav=await query('#task-content').boundingBox();
 assert.ok(nav.y<820,JSON.stringify(nav));
 assert.ok(await query('#fixture-notice').isVisible());
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
});
test('The same source used only for context does not imply primary imaging evidence',async()=>{
 const row={panel_id:'clinical_imaging',membership_id:'fixture',source_key:'Synthetic_Source_21',canonical_resource_id:'Synthetic_Source_21',membership_role:'context',evidence_layer:'registry_imaging_fields',catalog_identity_state:'unique',canonical_lineage_state:'established',family_identity_state:'single',load_status:'ok',load_state:'loaded'};
 await open('DALYCARE_clinical.html');
 const member={build_id:await page.evaluate(()=>window.DALYCARE_DIRECTORY.build_id),inventory:{schema_version:1,basis:'reviewed_exact_source_inventory',inventory_state:'present',rows:[row],diagnostics:[]}};
 await page.route('**/DALYCARE_membership.js',h=>h.fulfill({contentType:'text/javascript',body:'window.DALYCARE_MEMBERSHIP='+JSON.stringify(member)}));
 await open('DALYCARE_clinical.html#laboratory/lab-imaging',320,200);
 await page.unroute('**/DALYCARE_membership.js');
 assert.match(await query('#task-content').innerText(),/context only/i);
 assert.equal(await query('#topic-fields a:visible').count(),0);
});
test('Global search handles qualified names, keeps text private and restores the correct result',async()=>{
 await open('DALYCARE_clinical.html#treatment',320,200);
 const q='synthetic_source_0.Exact_field_11';
 await reveal(query('#search-query'));
 await search(q);
 await query('#search-query').press('Enter');
 await cleanAddress(q);
 assert.equal(await query('#search-results a').count(),1);
 await page.keyboard.press('Tab');
 const a=query('#search-results a');
 await focused(a);
 await a.press('Enter');
 await query('#detail-content [data-primary-answer]').waitFor();
 await cleanAddress(q);
 await page.goBack();
 await focused(a);
 assert.equal(await query('#search-query').inputValue(),q);
 await page.reload();await ready();
 assert.equal(await query('#search-query').inputValue(),'');
});
test('Data table filter and nested details return to their exact link. Tables can be read by keyboard',async()=>{
 await open('DALYCARE_outputs.html',320,200);
 const filter=query('#find-table');
 assert.equal(await filter.count(),1);
 await filter.fill('column_profiles');
 const a=query('#table-list a[href*="table=column_profiles"]').first();
 await cleanAddress('column_profiles');
 await a.press('Enter');
 const table=query('#detail-content table');
 await table.waitFor({state:'attached'});
 await reveal(table);
 assert.equal(await query('#detail-content .table-scroll[tabindex="0"][aria-label]').count(),1);
 assert.equal(await query('#detail-content thead th:not([scope=col])').count(),0);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
 await query(back).press('Enter');
 await focused(a);
 assert.equal(await filter.inputValue(),'column_profiles');
});
test('Reference search returns to the exact code on later pages',async()=>{
 await open('DALYCARE_clinical.html');
 await reveal(query('#reference-search'));
 await query('#reference-search').press('Enter');
 const next=query('#detail-content [data-next]');
 await next.waitFor();
 await next.press('Enter');
 await ready();
 const result=query('[data-definition]').nth(2);
 const label=await result.locator('..').locator('strong').innerText();
 assert.equal(await page.getByRole('button',{name:new RegExp('Open exact definition.*'+label)}).count(),1);
 await result.press('Enter');
 await query('#back-reference').press('Enter');
 await focused(result);
 assert.equal(await result.locator('..').locator('strong').innerText(),label);
});
