// ATLAS_TEST_SITE must be a synthetic single73 export with its metadata folder.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
let browser,p,url,entry;
const errors=[];
before(async()=>{
  assert.ok(process.env.ATLAS_TEST_SITE);
  const root=fs.realpathSync(process.env.ATLAS_TEST_SITE);
  entry=JSON.parse(fs.readFileSync(path.join(root,'DALYCARE_entry.js'),'utf8').split(' = ')[1].trim().slice(0,-1));
  assert.equal(entry.synthetic_validation,true);
  url=pathToFileURL(root+path.sep).href;
  browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
  p=await browser.newPage({offline:true,serviceWorkers:'block'});p.setDefaultTimeout(5000);
  p.on('pageerror',e=>errors.push(e.message));
  await p.context().route('**/*',r=>{if(r.request().url().startsWith(url))return r.continue();errors.push(r.request().url());return r.abort()});
});
after(async()=>{await browser?.close();assert.deepEqual(errors,[])});
const home=async()=>{await p.goto('about:blank');await p.goto(url+'DALYCARE_atlas.html')};
const ask=async q=>{
  await home();await p.fill('#research-query',q);await p.press('#research-query','Enter');
  await p.waitForSelector('[data-view="results"]');
  assert.equal(p.url(),url+'DALYCARE_atlas.html');
  assert.ok(!JSON.stringify(await p.evaluate(()=>history.state)).includes(q));
  return p.innerText('#matches');
};
test('Population context never changes a response question to a diagnosis interval',async()=>{
  for(const context of ['',' in newly diagnosed patients',' for patients with a prior diagnosis',' in patients at diagnosis']){
    const text=await ask('CLL response after treatment'+context);
    assert.match(text,/CLL · Response/i);assert.match(text,/CLL · Treatment/i);
    assert.doesNotMatch(text,/→/);
    if(context)assert.match(text,/Which two events/i);
  }
  for(const q of ['diagnosis before treatment and relapse','CLL response after diagnosis before treatment','diagnosis during treatment','diagnosis after second treatment or relapse']){
    assert.doesNotMatch(await ask(q),/→/);
  }
  for(const q of ['diagnosis without treatment','diagnosis not after treatment','no diagnosis before treatment']){
    assert.match(await ask(q),/no supported match/i);
  }
});
test('Clear ordered pairs still resolve in both directions',async()=>{
  for(const q of ['time from diagnosis to treatment','diagnosis before treatment','treatment after diagnosis','after diagnosis, treatment begins','fra diagnose til behandling']){
    assert.match(await ask(q),/Diagnosis → treatment/,q);
  }
  for(const q of ['time from treatment to diagnosis','treatment before diagnosis','diagnosis after treatment','fra behandling til diagnose']){
    assert.match(await ask(q),/Treatment → diagnosis/,q);
  }
});
test('Separate clauses cannot supply a missing study order',async()=>{
  for(const q of ['myeloma diagnosis before treatment, post-treatment creatinine',
    'myeloma diagnosis after treatment, pre-treatment creatinine',
    'myeloma treatment before diagnosis and post-treatment creatinine',
    'myeloma relapse after treatment, serum creatinine']){
    assert.match(await ask(q),/event order unresolved/i);
    await p.locator('#matches [data-topic="compare"]').first().click();
    await p.locator('[data-study="renal"]').first().click();
    const note=await p.innerText('#study-note');
    assert.match(note,/creatinine · event order unresolved/i);
    assert.doesNotMatch(note,/Matched topic · Creatinine (before|after)/i);
    await p.locator('[data-check]').first().click();await p.locator('[data-resume]').first().click();
    assert.equal(await p.innerText('#study-note'),note);
  }
});
for(const [label,file] of [['Clinical explorer','clinical'],['Data tables','outputs']]){
  test('Header preserves the study when opening '+label,async()=>{
    await ask('myeloma creatinine after treatment');
    await p.locator('#matches [data-topic="compare"]').first().click();
    await p.locator('[data-study="renal"]').first().click();await p.check('[data-progress="1"]');
    const note=await p.innerText('#study-note');
    const link=p.locator('nav a').filter({hasText:label}).first();
    const popup=p.waitForEvent('popup',{timeout:1400}).catch(()=>null);
    await link.press('Enter');const tab=await popup;
    if(tab){await tab.waitForLoadState();assert.ok(tab.url().startsWith(url+'DALYCARE_'+file+'.html'));await tab.close();}
    else await p.goBack();
    assert.doesNotMatch(await p.innerText('#workspace'),/previous selection expired/i);
    assert.ok(tab);assert.match(await link.getAttribute('aria-label'),/new tab/i);
    assert.ok(await link.evaluate(n=>n===document.activeElement));assert.ok(await p.isChecked('[data-progress="1"]'));
    assert.equal(await p.innerText('#study-note'),note);
    assert.doesNotMatch(JSON.stringify(await p.evaluate(()=>history.state))+p.url(),/creatinine/i);
  });
}
const cite=(body,e=entry)=>{
  const parent=e.parent_build_id||(e.build_origin==='collection'?'none (fresh collection)':'unknown');
  for(const text of [e.build_id,e.provenance,'Build origin · '+(e.build_origin||'unknown'),'Collection · '+e.outcomes.collection,'Interpretation · '+e.outcomes.interpretation,'Parent build · '+parent])
    assert.ok(body.includes(text),'Missing '+text);
};
test('Studies explicitly offers Resume and labels new examples before discarding context',async()=>{
  await ask('myeloma creatinine after treatment');
  await p.locator('#matches [data-topic="compare"]').first().click();
  await p.locator('[data-study="renal"]').first().click();
  await p.check('[data-progress="1"]');
  const note=await p.innerText('#study-note');
  await p.getByRole('button',{name:'Studies',exact:true}).first().click();
  assert.match(await p.innerText('#workspace'),/start a new example/i);
  await p.locator('[data-resume]').first().click();
  assert.ok(await p.isChecked('[data-progress="1"]'));
  assert.equal(await p.innerText('#study-note'),note);
});
test('Field metadata and measurement preview supply the same replayable key',async()=>{
  await home();
  await p.getByText('Search measurement evidence',{exact:true}).first().click();
  await p.selectOption('[data-ae-id="family"]',{label:'Measurement name'});
  await p.locator('[data-ae-row]').filter({hasText:'Measurement name'}).first().click();
  const key=await p.locator('.ae-preview code').last().innerText();
  assert.match(key,/^semantic_dictionary\.csv/);
  await p.locator('.ae-preview [data-field-meta]').click();
  assert.equal(await p.getByRole('dialog').locator('code').innerText(),key);
  await home();await p.fill('#research-query',key);await p.press('#research-query','Enter');
  await p.locator('[data-ae-row]').first().click();
  assert.equal(await p.locator('.ae-preview code').last().innerText(),key);
});
test('All worked study notes retain collection, interpretation and provenance',async()=>{
  for(const id of ['cll','lyfo','renal']){
    await home();await p.locator('[data-study="'+id+'"]').first().click();cite(await p.innerText('#study-note'));
  }
});
test('Field metadata preserves the selected field, keyboard position and search context',async()=>{
  await p.setViewportSize({width:320,height:820});
  const field='RKKP_DaMyDa.Reg_Creatinin_mikmoll';
  await ask(field);await p.evaluate(()=>document.documentElement.style.fontSize='200%');
  await p.locator('[data-exact]').first().click();await p.locator('[data-ae-row]').first().click();
  const preview=await p.innerText('.ae-preview'),snapshot=()=>p.locator('#run-evidence input,#run-evidence select').evaluateAll(nodes=>nodes.map(x=>x.value));
  const filters=await snapshot(),trigger='.ae-preview [data-field-meta]',nav='nav a[href="metadata/index.html"]';
  assert.equal(await p.locator(trigger).count(),1);
  for(const [selector,action] of [[trigger,'Escape'],[nav,'Back'],[trigger,'Return']]){
    await p.locator(selector).press('Enter');
    const dialog=p.getByRole('dialog');
    await dialog.getByText('csv_run',{exact:false}).first().waitFor();
    const detail=await dialog.innerText();
    cite(detail);assert.ok(detail.includes(field));assert.match(detail,/column_profiles/);
    assert.match(detail,/Registry assessment · (abstain|cite_grouped|cite_assessed_counts)/);
    assert.equal(await dialog.locator('a[href="metadata/index.html"]').getAttribute('target'),'_blank');
    assert.ok(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth));
    if(action==='Back')await p.goBack();
    else if(action==='Escape')await p.keyboard.press('Escape');
    else await dialog.getByRole('button',{name:/Return to field/}).click();
    await dialog.waitFor({state:'hidden'});
    assert.equal(await p.evaluate(sel=>document.activeElement.matches(sel),selector),true);
    assert.equal(await p.innerText('.ae-preview'),preview);assert.deepEqual(await snapshot(),filters);
    assert.equal(p.url(),url+'DALYCARE_atlas.html');
  }
  await p.goBack();await p.waitForSelector('[data-view="results"]');
  assert.equal(await p.inputValue('#research-query'),field);
  await p.goForward();await p.waitForSelector(trigger);await p.goForward();
  assert.ok((await p.getByRole('dialog').innerText()).includes(field));
  await p.keyboard.press('Escape');await p.getByRole('dialog').waitFor({state:'hidden'});
  assert.equal(await p.evaluate(sel=>document.activeElement.matches(sel),trigger),true);
});
test('A reconstructed export retains its parent and partial status in both notes and field metadata',async()=>{
  const data={...entry,provenance:'earlier_export',build_origin:'screened_reconstruction',parent_build_id:'bed0'.repeat(8),outcomes:{...entry.outcomes,collection:'partial',interpretation:'partial'}};
  const script=url+'DALYCARE_entry.js';
  await p.route(script,route=>route.fulfill({contentType:'text/javascript',body:'window.DALYCARE_ENTRY = '+JSON.stringify(data)+';'}));
  try{
    await home();await p.locator('[data-study="renal"]').first().click();cite(await p.innerText('#study-note'),data);
    await p.locator('[data-exact]').first().click();await p.locator('[data-ae-row]').first().click();
    await p.locator('[data-field-meta]').click();
    const dialog=p.getByRole('dialog');
    cite(await dialog.innerText(),data);
    const [guide]=await Promise.all([p.waitForEvent('popup'),dialog.getByRole('link').click()]);
    await guide.waitForLoadState();assert.equal(guide.url(),url+'metadata/index.html');await guide.close();
    assert.ok(await dialog.isVisible());
    await p.goBack();await dialog.waitFor({state:'hidden'});
    await p.goForward();await dialog.waitFor();cite(await dialog.innerText(),data);
    await p.reload();assert.match(await p.innerText('#workspace'),/previous selection expired/i);
  }finally{await p.unroute(script);}
});
test('A field reached from a study resumes the same reviewed steps after metadata',async()=>{
  await home();await p.locator('[data-study="renal"]').first().click();
  await p.check('[data-progress="1"]');await p.locator('[data-exact]').first().click();
  await p.locator('[data-ae-row]').first().click();await p.locator('[data-field-meta]').click();
  await p.getByRole('dialog').getByRole('button',{name:/Return to field/}).click();
  await p.locator('[data-resume]').first().click();assert.ok(await p.isChecked('[data-progress="1"]'));
  assert.equal(await p.locator('[data-progress]:checked').count(),1);
});
test('Home accepts a structured replay link and stops on stale, duplicate, or missing selectors',async()=>{
  const registration=f=>{
    const js=fs.readFileSync(path.join(process.env.ATLAS_TEST_SITE,f),'utf8');
    return JSON.parse(js.slice(js.indexOf('(')+1,js.lastIndexOf(')')));
  };
  const table='semantic_dictionary',source='SP_VitaleVaerdier',field='displayname';
  const shards=registration('table-descriptors/'+table+'.js').table.shards.filter(s=>s.fields.some(([s])=>s===source));
  const row=shards.flatMap(s=>JSON.parse(registration(s.src).rows_json)).findLast(r=>r.data_shape==='long_descriptor_table'&&r.value_column==='numericvalue');
  const params={table,source,field,item:row.semantic_id,descriptor:row.raw_descriptor,value_column:row.value_column,run:entry.run_id,build:entry.build_id};
  const link=scope=>'DALYCARE_outputs.html?'+new URLSearchParams(scope),href=link(params);
  await ask(href);
  assert.equal(await p.locator('#matches a').first().getAttribute('href'),href);
  for(const bad of [href+'&field=displayname',href.replace('&field=displayname',''),href.replace(entry.build_id,'wrong'),href.replace(entry.run_id,'wrong'),href+'&q=CLL',
    link({...params,value_column:'ghost'}),link({...params,descriptor:'free text'}),link({...params,item:'unknown'}),link({...params,value_column:'meas_value'})]){
    await ask(bad);await p.locator('#matches').getByText('Unverified citation.').first().waitFor();
    assert.equal(await p.locator('#matches a').count(),0);
  }
});
