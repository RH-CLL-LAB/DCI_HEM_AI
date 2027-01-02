// ATLAS_TEST_SITE must be an extracted, synthetic single73 R export.
// Cold sizes come from Chromium's file requests and filesystem byte counts.
const {test,before,after,beforeEach,afterEach}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL,fileURLToPath}=require('node:url');
const {chromium}=require('playwright');
const root=fs.realpathSync(process.env.ATLAS_TEST_SITE);
const url=pathToFileURL(root+path.sep).href;
function read(relative){
  assert.match(relative,/^[A-Za-z0-9_/-]+\.js$/);
  const js=fs.readFileSync(path.join(root,relative),'utf8');
  return JSON.parse(js.slice(js.indexOf('{'),js.lastIndexOf('}')+1));
}
const dir=read('DALYCARE_directory.js'),entry=read('DALYCARE_entry.js');
assert.equal(dir.synthetic_validation,true);
assert.equal(entry.synthetic_validation,true);
assert.equal(entry.run_id,dir.run_id);
assert.equal(entry.build_id,dir.build_id);
assert.ok([6,73].includes(dir.sources.length));
const run=entry.run_id,build=entry.build_id;
const budget=JSON.parse(fs.readFileSync(path.join(root,'loading-budget.json'),'utf8'));
assert.equal(budget.build_id,build);
assert.equal(budget.limit,524288);
assert.ok(budget.routes.length>0&&budget.routes.every(r=>Number.isSafeInteger(r.bytes)&&r.bytes>0&&r.bytes<=budget.limit));
function tableRows(id){
  const record=read('table-descriptors/'+id+'.js');
  assert.equal(record.build_id,build);
  assert.equal(record.table.id,id);
  return record.table.shards.flatMap(s=>{
    const data=read(s.src);
    assert.equal(data.build_id,build);assert.equal(data.table_id,id);assert.equal(data.shard_id,s.id);
    return JSON.parse(data.rows_json);
  });
}
const registry=tableRows('registry_field_summaries');
// The deliberately downgraded upgrade fixture must never replay old groups.
const closedUpgrade=process.env.ATLAS_UPGRADE_EXPECT_CLOSED==='1';
const assessed=registry.find(r=>r.summary_status===(closedUpgrade?'invalid_contract':'published')&&r.kind==='numeric');
assert.ok(assessed);
if(closedUpgrade)assert.equal(registry.filter(r=>r.summary_status==='published'&&r.kind==='numeric').length,0);
const fieldScope={table:'registry_field_summaries',source:assessed.table_name,field:assessed.source_column,run,build};
const dictionary=tableRows('npu_display_dictionary');
const short=dictionary.find(r=>/^NPU\d{4}$/.test(r.code)&&
  dictionary.some(x=>x.code==='NPU0'+r.code.slice(3))&&dictionary.some(x=>x.code!==r.code&&x.code.startsWith(r.code)));
assert.ok(short,'fixture must contain a short code, a prefix collision and a padded variant');
const padded=dictionary.find(r=>r.code==='NPU0'+short.code.slice(3));
const fallback=dictionary.find(r=>r.status==='reviewed_legacy_reference');
assert.ok(fallback);
const home='DALYCARE_atlas.html',clinical='DALYCARE_clinical.html',link=selectors=>'DALYCARE_outputs.html?'+new URLSearchParams(selectors);
const failures=[];
let browser,ctx,p,files;
before(async()=>{
  browser=await chromium.launch({channel:'chrome',headless:true,args:[
    '--disable-background-networking','--disable-sync','--no-first-run','--disable-extensions','--disable-component-update'
  ]});
});
beforeEach(async()=>{
  ctx=await browser.newContext({offline:true,serviceWorkers:'block',viewport:{width:360,height:800}});
  await ctx.route('**/*',route=>{
    if(route.request().url().startsWith(url))return route.continue();
    failures.push('Unexpected request outside the synthetic export');return route.abort();
  });
  p=await ctx.newPage();p.setDefaultTimeout(5000);
  p.on('pageerror',err=>failures.push(err.message));
  p.on('request',req=>{
    if(!req.url().startsWith(url))return;
    const file=fs.realpathSync(fileURLToPath(req.url()));
    assert.ok(file.startsWith(root+path.sep));
    files.push(path.relative(root,file).replaceAll('\\','/'));
  });
});
afterEach(async()=>ctx?.close());
after(async()=>{await browser?.close();assert.deepEqual(failures,[])});
async function open(href){
  await p.goto('about:blank');files=[];
  await p.goto(url+href);
  if(href===home)return p.waitForSelector('[data-view="home"]');
  await p.waitForFunction(()=>/^(Complete|No exact|Load failed)/.test(document.querySelector('#load-state').textContent));
}
function cold(t,route,required=[]){
  const assets=files.slice();
  if(!assets.includes('favicon.svg'))assets.push('favicon.svg');
  for(const name of ['DALYCARE_search.js','DALYCARE_directory.js',...required])assert.ok(assets.includes(name),name);
  assert.equal(assets.filter(n=>n.endsWith('.html')).length,1);
  const bytes=assets.reduce((n,f)=>n+fs.statSync(path.join(root,f)).size,0);
  const expected=budget.routes.find(r=>r.route===route)?.bytes;
  t.diagnostic(dir.sources.length+' sources · '+bytes+' bytes · '+assets.length+' cold assets · route ceiling '+expected);
  assert.ok(bytes<=budget.limit,'Cold startup exceeds 512 KiB');
  assert.ok(bytes<=expected,'Measured requests exceed the declared route budget');
}
async function ask(q){
  await p.fill('#research-query',q);await p.press('#research-query','Enter');
  await p.waitForSelector('[data-view="results"]');
  assert.equal(p.url(),url+home);
  assert.ok(!JSON.stringify(await p.evaluate(()=>history.state)).includes(q));
}
const state=role=>p.locator('#load-state').and(p.getByRole(role)).waitFor();
test('Cold Home uses only the public indexes. Study milestones stay separate across Resume, new starts and reload',async t=>{
  await open(home);cold(t,'home',['atlas-workspace.js']);
  assert.ok(!files.some(s=>/output-shards|table-descriptors/.test(s)));
  await ask('myeloma kreatinin efter behandlingsophør');
  await p.locator('#matches [data-topic="compare"]').first().click();
  await p.locator('[data-study="renal"]').first().press('Enter');
  const note=await p.innerText('#study-note');
  assert.match(note,/after treatment cessation/i);assert.doesNotMatch(note,/baseline|actual first administration/i);
  await p.check('[data-progress="1"]');
  const studies=()=>p.getByRole('button',{name:'Studies',exact:true}).first().click();
  await studies();await p.locator('[data-resume]').first().click();
  assert.equal(await p.innerText('#study-note'),note);assert.ok(await p.isChecked('[data-progress="1"]'));
  await studies();await p.locator('[data-study="renal"]').first().click();
  assert.equal(await p.locator('[data-progress]:checked').count(),0);
  await p.goBack();await p.locator('[data-resume]').first().click();
  assert.ok(await p.isChecked('[data-progress="1"]'));
  await p.reload();await p.waitForSelector('[data-view="expired"]');
  assert.equal(await p.locator('[data-progress]').count(),0);
});
test('Direct study starts do not inherit marks from a prior direct study',async()=>{
  await open(home);
  for(const id of ['cll','lyfo','renal']){
    const example=()=>p.locator('[data-study="'+id+'"]').first().click();
    const studies=()=>p.getByRole('button',{name:'Studies',exact:true}).first().click();
    await example();
    await p.check('[data-progress="1"]');await studies();await example();
    assert.equal(await p.locator('[data-progress]:checked').count(),0);
    await p.goBack();await p.locator('[data-resume]').first().click();
    assert.ok(await p.isChecked('[data-progress="1"]'));
    await studies();
  }
});
test((closedUpgrade?'Upgraded invalid contract stays closed':'Cold grouped result exposes bounds')+' and its caption reopens a pinned ordinary citation',async t=>{
  await open(link(fieldScope));await state('status');
  cold(t,'registry_field_summaries exact field detail (largest shard)',['atlas-reader.js','atlas-shell.js','atlas-topic.js','registry-v2.js']);
  const facts=await p.innerText('#detail-content [data-primary-answer]');
  if(closedUpgrade){
    assert.match(facts,/failed validation/i);
    assert.doesNotMatch(facts,/Q1|IQR bounds|midpoint mean|\d+ distinct people/i);
  }else assert.match(facts,/Q1[\s\S]*Median[\s\S]*Q3[\s\S]*IQR bounds/);
  const citation=await p.innerText('.evidence-caption code');
  assert.equal(citation,[fieldScope.table,fieldScope.source,fieldScope.field,run,'build '+build].join(' / '));
  await open(home);await ask(citation);
  const href=await p.locator('#matches a').first().getAttribute('href');
  assert.equal(href,link(fieldScope));
  await open(href);await state('status');
  assert.equal(await p.innerText('.evidence-caption code'),citation);
});
test('Stale, partial, duplicated or conflicting ordinary selectors alert before any evidence transfer',async()=>{
  const {build:ignored,...part}=fieldScope,valid=link(fieldScope);
  for(const bad of [link({...fieldScope,run:'stale'}),link({...fieldScope,build:'old'}),link(part),valid+'&build='+build,
    valid+'#variables?source=other',valid+'#variables?field='+fieldScope.field,link(part)+'#variables?build='+build]){
    await open(bad);await state('alert');
    assert.equal(await p.locator('#detail-content :is(tbody,.evidence-caption,[data-primary-answer])').count(),0);
    assert.ok(!files.some(f=>/^output-shards\//.test(f)));
  }
  await open(link({table:fieldScope.table,source:fieldScope.source,field:fieldScope.field}));await state('status');
  assert.equal(await p.locator('#detail-content tbody tr').count(),1);
});
test('A protected or unapproved numeric registry row supplies no grouped statistics',async()=>{
  const held=registry.find(r=>r.kind==='numeric'&&r.summary_status!=='published'&&r.denominator_n==null&&r.table_name===assessed.table_name&&r.source_column!==assessed.source_column);
  assert.ok(held);
  await open(link({...fieldScope,field:held.source_column}));await state('status');
  const text=await p.innerText('#detail-content [data-primary-answer]');
  assert.doesNotMatch(text,/Q1|IQR bounds|midpoint mean|\d+ distinct people/i);
});
test('A measurement citation reopens exactly one definition. Invalidating its build yields an alert',async t=>{
  const table='semantic_dictionary';
  const m=tableRows(table).findLast(r=>r.data_shape==='long_descriptor_table'&&r.value_column==='numericvalue');
  assert.ok(m);
  const href=link({table,source:m.source_name,field:m.raw_column,item:m.semantic_id,descriptor:m.raw_descriptor,value_column:m.value_column,run,build});
  await open(href);await state('status');cold(t,'semantic_dictionary exact field detail (largest shard)',['atlas-topic.js']);
  assert.equal(await p.locator('[data-replay]').getAttribute('href'),href);
  assert.equal(await p.locator('#detail-content tbody tr').count(),1);
  await open(href.replace('&build='+build,'&build=old'));await state('alert');
  assert.equal(await p.locator('.evidence-caption').count(),0);
});
for(const [kind,row] of [['short',short],['padded',padded],['legacy',fallback]]){
  test('Cold '+kind+' NPU definition · exact code, one reference pair and no usage inference',async t=>{
    const code=row.code;
    await open(clinical+'#laboratory/lab-npu?'+new URLSearchParams({q:code,item:code}));
    await p.waitForFunction(()=>document.querySelector('#load-state').textContent.includes('reference definition'));
    await state('status');cold(t,'selected NPU item (largest actual dependency pair)',['atlas-route-laboratory.js']);
    for(const id of ['npu_reference_search','npu_display_dictionary'])assert.equal(files.filter(f=>f.startsWith('output-shards/'+id+'-')).length,1);
    const article=p.locator('#detail-content [data-primary-answer]');
    assert.equal(await article.count(),1);
    assert.ok((await article.locator('h2').innerText()).startsWith(code+' · '));
    const text=await article.innerText();
    assert.match(text,/do not establish observed usage/i);
    if(kind==='legacy'){
      assert.match(text,/legacy reference.*fallback/i);assert.doesNotMatch(text,/Official definition|pinned release/i);
    }else assert.match(text,/Pinned release · active/);
    await open(home);await ask(code.toLowerCase());await p.locator('[data-code]').click();
    await p.locator('[data-ae-id="total"]').and(p.getByRole('status')).waitFor();
    const rows=p.locator('[data-ae-row]').filter({hasText:'NPU definition'});
    assert.equal(await rows.count(),1);assert.match(await rows.innerText(),/Reference only/i);
    assert.ok((await rows.innerText()).split(/\s+/).includes(code));
    await rows.press('Enter');
    assert.equal(await p.locator('.ae-preview code').last().innerText(),'npu_display_dictionary.csv · '+code);
    const target=await p.locator('.ae-preview a').first().getAttribute('href');
    assert.equal(new URLSearchParams(target.split('?')[1]).get('item'),code);
  });
}
