// Verify the fictional standalone pilot in a fresh, offline Chromium context.
const {test,before,after,beforeEach,afterEach}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {createHash}=require('node:crypto'),{chromium}=require('playwright');
assert.ok(process.env.ATLAS_TEST_PILOT,'Set ATLAS_TEST_PILOT to the freshly generated fictional pilot site');
const root=fs.realpathSync(process.env.ATLAS_TEST_PILOT);
const bytes=name=>fs.readFileSync(path.join(root,name));
const catalog=JSON.parse(bytes('catalog.json')),manifest=JSON.parse(bytes('manifest.json'));
assert.equal(catalog.synthetic_only,true);
assert.equal(catalog.run_id,'FICT-I25-01');
assert.equal(manifest.run_id,catalog.run_id);assert.equal(manifest.build_id,catalog.build_id);
const files=['bands.csv','catalog.json','code_inventory.csv','definitions.csv','discovery.csv','field_coverage.csv','quartiles.csv'];
assert.equal(catalog.schema_version,'pilot-3');
files.push('code_union.csv');
const definitions=catalog.tables.find(t=>t.id==='definitions').claims;
const url=pathToFileURL(path.join(root,'index.html')).href;
const errors=[];
let browser,ctx,p,requests;
before(async()=>{
  browser=await chromium.launch({channel:'chrome',headless:true,args:[
    '--disable-background-networking','--disable-sync','--no-first-run','--disable-extensions','--disable-component-update'
  ]});
});
beforeEach(async()=>{
  ctx=await browser.newContext({offline:true,serviceWorkers:'block'});requests=[];
  await ctx.route('**/*',route=>{
    if(route.request().url()===url)return route.continue();
    errors.push('Unexpected request outside the single pilot page');return route.abort();
  });
  p=await ctx.newPage();p.setDefaultTimeout(5000);
  p.on('pageerror',err=>errors.push(err.message));
  p.on('request',req=>requests.push(req.url()));
  p.on('console',message=>{if(message.text().includes('FictionalMarker'))errors.push('Search leaked to console')});
  await p.goto(url);
});
afterEach(async()=>{await ctx?.close();assert.deepEqual(requests,[url])});
after(async()=>{await browser?.close();assert.deepEqual(errors,[])});
const search=async q=>{
  const field=p.getByRole('textbox',{name:'Exact F-LAB code'});
  await field.fill(q);await field.press('Enter');
  return p.getByRole('status').innerText();
};
test('Exact definitions preserve code, specimen, source scope and uncollected observation status',async()=>{
  if(definitions.length===0){
    for(const code of ['F1234','F01234']){
      const text=await search(code);
      assert.match(text,/No confirmed definition/);
      assert.doesNotMatch(text,/Moss signal|Sky signal|Definition confirmed/);
    }
    assert.equal(await p.locator('#defs tbody tr').count(),0);
    return;
  }
  assert.equal(definitions.length,6);
  for(const d of definitions){
    assert.deepEqual([d.evidence,d.system,d.edition,d.source,d.day,d.observation],['REF-A','F-LAB','E1','FICT-LAB','2024-06-01','not_collected']);
    const text=await search(d.code);
    assert.ok(text.includes(d.code+' · '+d.label));assert.ok(text.includes('Specimen '+d.specimen));
    assert.match(text,/Observations not collected/i);assert.doesNotMatch(text,/people|records|usage|clinical equivalence/i);
    assert.equal(await p.locator('#defs tr[data-match]').count(),1);
    assert.equal(await p.locator('#defs tr[data-match] td').first().textContent(),d.code);
  }
  for(const [code,label] of [['F1234','Sky signal'],['F01234','Moss signal']]){
    await p.getByRole('button',{name:'Try '+code,exact:true}).click();
    assert.equal(await p.innerText('#result strong'),code+' · '+label);
  }
  assert.match(await p.innerText('#lookup'),/F-LAB\s+·\s+Edition E1\s+·\s+1 June 2024\s+·\s+REF-A/);
});
test('A malformed, partial or multiple code cannot broaden lookup or leak the query',async()=>{
  const state=()=>p.evaluate(()=>[location.href,history.state,history.length,localStorage.length,sessionStorage.length]);
  const start=await state();
  for(const q of ['','f1234','F123','F001234','F12340','F1234 F01234','F1234 / blue','FictionalMarker <b>F1234</b>']){
    const text=await search(q);
    assert.match(text,/No confirmed definition/i);assert.match(text,/not collected/i);
    assert.doesNotMatch(text,/signal|FictionalMarker|definition confirmed/i);
    assert.equal(await p.locator('#defs tr[data-match]').count(),0);
    assert.deepEqual(await state(),start);
  }
  assert.doesNotMatch(await p.innerText('body'),/FictionalMarker/);
});
test('Declaration, catalogue, local evidence links and SHA-256 digests agree',async()=>{
  const expected=[...files,'index.html'].sort();
  assert.deepEqual(Object.keys(manifest.files).sort(),expected);
  assert.deepEqual(fs.readdirSync(root).sort(),[...expected,'manifest.json'].sort());
  for(const name of expected){
    assert.equal(fs.realpathSync(path.join(root,name)),path.join(root,name));
    assert.equal(createHash('sha256').update(bytes(name)).digest('hex'),manifest.files[name]);
  }
  const links=await p.locator('#files a').evaluateAll(nodes=>nodes.map(el=>el.getAttribute('href')).sort());
  assert.deepEqual(links,[...files,'manifest.json'].sort());
  for(const table of catalog.tables){
    const line=p.locator('#files li').filter({has:p.locator('a[href="'+table.file+'"]')});
    assert.equal(await line.locator('code').innerText(),table.sha256);
    assert.equal(table.sha256,manifest.files[table.file]);
    assert.ok((await line.innerText()).includes(table.rows+' rows'));
    assert.equal(bytes(table.file).toString('utf8').trim().split(/[\r\n]+/).length,table.rows+1);
  }
  const provenance=await p.innerText('#files');
  assert.ok(provenance.includes(catalog.run_id)&&provenance.includes(catalog.build_id));
  assert.equal(await p.locator('a').count(),links.length+4);
  for(const target of ['lookup','counts','values','files']){
    await p.locator('nav a[href="#'+target+'"]').press('Enter');
    assert.equal(p.url(),url+'#'+target);await p.locator('#'+target+' h2').waitFor();
  }
});
test('Separate evidence tables retain record and person denominators, grouped quartiles and unit',async()=>{
  const rows=selector=>p.locator(selector+' tbody tr').evaluateAll(items=>items.map(r=>Array.from(r.cells,x=>x.textContent)));
  assert.deepEqual(await rows('#counts > .scroll'),[['F02000','600','1000','100','300'],['F03000','400','1000','250','300']]);
  assert.match(await p.innerText('#counts'),/FICT-COUNTS/);
  await p.locator('#counts summary').click();
  assert.match(await p.innerText('#counts'),/recognition alone does not establish a local grouping/i);
  {
    const coverage=await rows('#counts details');
    assert.deepEqual(coverage.at(-1),['FICT-PAIR','1000','1000','300','300']);
    assert.deepEqual(coverage.find(row=>row[0]==='locally_grouped'),['locally_grouped','1','2','600','1000','100','300']);
  }
  const quartiles=await rows('#values > .scroll');
  assert.equal(quartiles.length,6);
  assert.deepEqual(quartiles.slice(0,2),[
    ['overall','Person medians','100 people','FICT-U','B2','B2','B2','0','20'],
    ['overall','Readings','280 readings','FICT-U','B2','B3','B3','0','50']
  ]);
  assert.ok(quartiles.every(r=>r.slice(4,7).every(b=>/^B\d+$/.test(b))));
  assert.deepEqual(quartiles.slice(2).map(r=>r[2]),['60 people','140 readings','60 people','140 readings']);
  const headers=await p.locator('#values > .scroll th').allTextContents();
  assert.deepEqual(headers.slice(-2),['Nearest-rank IQR lower','Nearest-rank IQR upper']);
  const visible=await p.innerText('#values');
  assert.match(visible,/valid,? uncensored/i);
  assert.match(visible,/do not bound the interpolated type 7 IQR/i);
  assert.equal(catalog.measurement.bounds_type7,false);
  assert.equal(catalog.measurement.quantile_method,'nearest_rank_ceiling_np');
  await p.locator('#values summary').click();
  const bands=await rows('#values details');
  assert.deepEqual(bands[0].slice(0,3),['overall','Person medians','100 people']);
  assert.deepEqual(bands[4].slice(0,3),['overall','Readings','280 readings']);
  assert.equal(bands[0].at(-3),'open');
  assert.equal(bands[3].at(-2),'open');
  assert.equal(await p.locator('table thead th:not([scope="col"])').count(),0);
});
for(const [width,scale] of [[1280,100],[360,100],[320,100],[320,200]]){
  test('Pilot controls and page fit '+width+'px at '+scale+'% root text',async()=>{
    await p.setViewportSize({width,height:820});
    await p.evaluate(n=>document.documentElement.style.fontSize=n+'%',scale);
    for(const node of await p.locator('summary').all())await node.press('Enter');
    await p.getByRole('button',{name:'Try F1234',exact:true}).click();
    assert.match(await p.innerText('#result'),definitions.length ? /Sky signal/ : /No confirmed definition/);
    await p.fill('#token','F01234');await p.locator('#go').click();
    assert.match(await p.innerText('#result'),definitions.length ? /Moss signal/ : /No confirmed definition/);
    const layout=await p.evaluate(()=>({
      viewport:innerWidth,content:document.documentElement.scrollWidth,
      overflow:[...document.querySelectorAll('h1,h2,section,summary,header,.panel,.brand,.lookup,button,#result,#token,footer')]
        .filter(el=>el.getBoundingClientRect().right>innerWidth+1||el.getBoundingClientRect().left< -1||el.scrollWidth>el.clientWidth+1)
        .map(el=>[el.id||el.className||el.tagName,el.scrollWidth,el.clientWidth])
    }));
    assert.deepEqual(layout,{viewport:width,content:width,overflow:[]});
  });
}
