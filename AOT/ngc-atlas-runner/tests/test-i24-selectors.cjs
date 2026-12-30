// ATLAS_TEST_SITE points to an extracted synthetic single73 site. No server needed.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=fs.realpathSync(process.env.ATLAS_TEST_SITE),url=pathToFileURL(root+path.sep).href;
const read=f=>fs.readFileSync(path.join(root,f),'utf8').trim();
const directory=JSON.parse(read('DALYCARE_directory.js').split(' = ')[1].slice(0,-1));
assert.equal(directory.synthetic_validation,true);
const registration=f=>{const js=read(f);return JSON.parse(js.slice(js.indexOf('(')+1,js.lastIndexOf(')')))};
const table='semantic_dictionary',source='SP_VitaleVaerdier',field='displayname';
const descriptor=registration('table-descriptors/'+table+'.js').table;
const shards=descriptor.shards.filter(s=>s.fields.some(([s])=>s===source));
const records=shards.flatMap(shard=>JSON.parse(registration(shard.src).rows_json).map((r,i)=>({r,shard,i})));
const measures=records.filter(({r})=>r.data_shape==='long_descriptor_table'&&r.value_column==='numericvalue');
const first=measures[0].r,last=measures.at(-1).r;
const selector=r=>({table,source,field,item:r.semantic_id,descriptor:r.raw_descriptor,value_column:r.value_column,run:directory.run_id,build:directory.build_id});
const link=scope=>'DALYCARE_outputs.html?'+new URLSearchParams(scope);
let browser,p;
const errors=[];
before(async()=>{
  assert.notEqual(first.raw_descriptor,last.raw_descriptor);
  assert.notEqual(shards[0].id,measures.at(-1).shard.id,'test must challenge a later shard');
  browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run','--disable-extensions','--disable-component-update']});
  p=await browser.newPage({offline:true,serviceWorkers:'block',viewport:{width:320,height:820}});
  p.setDefaultTimeout(5000);
  // Resource Timing may omit file: loads. Observe inserted shard scripts directly.
  await p.addInitScript(()=>{
    window.shardReads=[];
    new MutationObserver(changes=>{
      for(const change of changes)for(const node of change.addedNodes)
        if(node.tagName==='SCRIPT'&&node.src.includes('/output-shards/'))window.shardReads.push(node.src);
    }).observe(document,{childList:true,subtree:true});
  });
  p.on('pageerror',e=>errors.push(e.message));
  await p.route('**/*',r=>{if(r.request().url().startsWith(url))return r.continue();errors.push(r.request().url());return r.abort()});
});
after(async()=>{await browser?.close();assert.deepEqual(errors,[])});
const wait=()=>p.waitForFunction(()=>/^(Complete|Load failed|No exact)/.test(document.querySelector('#load-state').textContent));
async function open(href){await p.goto('about:blank');await p.goto(url+href);await wait()}
async function exact(r){
  await wait();
  const text=await p.innerText('#detail-content');
  assert.match(text,/1 matching screened rows?\b/i);
  assert.ok(text.includes(r.raw_descriptor));
  assert.ok(!text.includes(r===last?first.raw_descriptor:last.raw_descriptor));
  assert.equal(await p.locator('#detail-content tbody tr').count(),1);
  assert.equal(await p.locator('#detail-content [data-next]').count(),0);
  const citation=p.locator('.evidence-caption [data-replay]');
  assert.equal(await p.locator('.evidence-caption code').count(),1,'one unambiguous text to paste');
  assert.equal(await citation.count(),1);
  const href=await citation.getAttribute('href');
  assert.equal(href,link(selector(r)));
  assert.ok((await citation.innerText()).includes(href));
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'citation fits a narrow screen');
  return href;
}
test('Later page and shared result column produce distinct replayable citations, one cold shard each',async()=>{
  const links=[];
  for(const r of [last,first]){
    await open(link({table,source,field,item:r.semantic_id}));
    links.push(await exact(r));
    const reads=await p.evaluate(()=>window.shardReads.length);
    assert.equal(reads,1);
    await open(links.at(-1));await exact(r);
  }
  assert.notEqual(...links);
});
test('Meaning from a shared result column lists only its definitions. Keyboard return and replay preserve the selected row',async()=>{
  await open(link({table:'column_profiles',source,field:last.value_column}));
  await p.locator('[href*="table=semantic_dictionary"]').filter({hasText:/Open reviewed definition/}).click();await wait();
  const choices=p.locator('#detail-content [data-measurement]');
  assert.equal(await choices.count(),measures.length);
  const href=link(selector(last)),choice=choices.and(p.locator('[href="'+href+'"]'));
  await choice.focus();await choice.press('Enter');await exact(last);
  await p.locator('#field-return-link').click();
  await p.waitForFunction(h=>document.activeElement.getAttribute('href')===h,href);
  await choice.click();await exact(last);
  await p.locator('#detail-content a[href*="table=column_profiles"]').filter({hasText:last.value_column}).click();await wait();
  const selected=p.locator('#detail-content a[href="'+href+'"]');
  assert.equal(await selected.count(),1);
  await selected.click();await exact(last);
});
test('Unknown, incomplete, duplicate, wrong-field, wrong-source and stale selectors fail closed',async()=>{
  const valid=selector(last);
  for(const bad of [{item:'invented'},{item:''},{descriptor:'other'},{value_column:'meas_value'},{field:'numericvalue'},
    {source:'SP_PatientInfo'},{run:'other'},{build:'old'},{table:'column_profiles'},{field:''},{q:'weight'}]){
    await open(link({...valid,...bad}));
    assert.equal(await p.getAttribute('#load-state','role'),'alert',JSON.stringify(bad));
    assert.equal(await p.locator('#detail-content :is(tbody,.evidence-caption,[data-primary-answer])').count(),0);
    assert.match(await p.innerText('#detail-content'),/browse/i);
  }
  const {item,...missingItem}=valid;
  for(const bad of [link(missingItem),link(valid)+'&item='+item,link(valid)+'#variables?build=old',
    link({source,table,field,item})+'&table=column_profiles',link({source,field,item}),link({source,table,field,item:'bogus'})]){
    await open(bad);assert.equal(await p.getAttribute('#load-state','role'),'alert');
    assert.equal(await p.locator('.evidence-caption').count(),0);
  }
  await p.locator('#detail-content a').first().click();await wait();
  assert.equal(await p.getAttribute('#load-state','role'),'status');
  assert.equal(await p.locator('.evidence-caption [data-replay]').count(),0);
});
test('Ambiguous IDs and disagreement between a locator and its screened row cannot select definitions',async()=>{
  await open(link({table,source,field}));
  const outcome=await p.evaluate(async params=>{
    const reader=window.DALYCARE_OUTPUTS,t=await reader.ensureDescriptor(params.table);
    const locators=t.shards.flatMap(s=>s.measurements||[]),selected=locators.find(m=>m[1]===params.item);
    const other=locators.find(m=>m[1]!==params.item),old=other[1];
    const scan=()=>reader.scanTable(params.table,'',0,null,null,{...params,measurement:params});
    other[1]=params.item;
    const duplicates=(await scan()).rows.length;
    other[1]=old;
    selected[2]=params.descriptor='Incorrect descriptor';
    try{await scan()}catch(e){return {duplicates,error:e.message}}
  },selector(last));
  assert.equal(outcome?.duplicates,0);
  assert.match(outcome.error,/locator disagrees/i);
});
test('Generated measurement locators agree with screened rows. Legacy ordinary navigation still works',async()=>{
  for(const {r,shard,i} of measures){
    assert.deepEqual(shard.measurements?.find(m=>m[0]===i),[i,r.semantic_id,r.raw_descriptor,r.value_column]);
  }
  await open(link({table,source,field}));
  const ordinary=await p.evaluate(async({table,source,field})=>{
    const reader=window.DALYCARE_OUTPUTS,t=await reader.ensureDescriptor(table);
    for(const shard of t.shards)delete shard.measurements;
    return (await reader.scanTable(table,'',0,null,null,{source,field})).rows;
  },{table,source,field});
  assert.ok(ordinary.length&&ordinary.every(r=>r.raw_column===field&&r.source_name===source));
});
