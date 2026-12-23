// ATLAS_TEST_SITE must name an extracted synthetic six- or 73-source R export. Run with node --test.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL,fileURLToPath}=require('node:url');
const {chromium}=require('playwright');
const errors=[];
let browser,context,p,url,entry,catalogue;
before(async()=>{
  assert.ok(process.env.ATLAS_TEST_SITE);
  const root=fs.realpathSync(process.env.ATLAS_TEST_SITE);
  const readLocal=name=>{
    const js=fs.readFileSync(path.join(root,name),'utf8');
    return JSON.parse(js.slice(js.indexOf('{'),js.lastIndexOf('}')+1));
  };
  entry=readLocal('DALYCARE_entry.js');
  assert.equal(entry.synthetic_validation,true);
  assert.equal(entry.metadata,'metadata/index.html');
  catalogue=readLocal('DALYCARE_output_catalogue.js');
  assert.equal(catalogue.build_id,entry.build_id);
  assert.equal(catalogue.run_id,entry.run_id);
  url=pathToFileURL(root+path.sep).href;
  browser=await chromium.launch({channel:'chrome',headless:true,
    args:['--disable-background-networking','--disable-sync','--no-first-run']});
  context=await browser.newContext({offline:true,serviceWorkers:'block',acceptDownloads:false});
  context.setDefaultTimeout(6000);
  await context.route('**/*',route=>{
    const request=route.request().url();
    if(request.startsWith(url)&&fs.existsSync(fileURLToPath(request))&&
       fs.realpathSync(fileURLToPath(request)).startsWith(root+path.sep))return route.continue();
    errors.push('Request outside synthetic site or missing asset');
    return route.abort();
  });
  context.on('page',page=>page.on('pageerror',err=>errors.push(err.message)));
  p=await context.newPage();
});
after(async()=>{await browser?.close();assert.deepEqual(errors,[])});
const home=async()=>{await p.goto('about:blank');await p.goto(url+'DALYCARE_atlas.html')};
const ask=async q=>{await p.fill('#research-query',q);await p.press('#research-query','Enter')};
const opened=async link=>{
  assert.equal(await link.count(),1);
  const [detail]=await Promise.all([p.waitForEvent('popup'),link.click()]);
  await detail.waitForLoadState('domcontentloaded');
  return detail;
};
const matches=()=>p.locator('#matches');
const citation=()=>['registry_field_summaries','RKKP_DaMyDa','Reg_Haemoglobin',entry.run_id].join(' / ');
test('Metadata is discoverable on Home, a research question and its own search result',async()=>{
  await home();
  const link=p.getByRole('link',{name:/^Metadata\b/});
  assert.equal(await link.count(),1);
  assert.equal(await link.getAttribute('href'),'metadata/index.html');
  await p.locator('[data-topic=compare]').first().click();
  assert.equal(await link.getAttribute('href'),'metadata/index.html');
  await p.goBack();await ask('metadata');
  const detail=await opened(matches().getByRole('link',{name:/^Metadata\b/}));
  assert.equal(detail.url(),url+'metadata/index.html');
  await detail.close();
});
test('Missing or unrecognised metadata paths provide no link and keep normal search usable',async()=>{
  for(const metadata of [undefined,'../metadata/index.html','metadata/index.html?other']){
    const target=url+'DALYCARE_entry.js';
    await p.route(target,r=>r.fulfill({contentType:'text/javascript',
      body:'window.DALYCARE_ENTRY = '+JSON.stringify({...entry,metadata})+';'}));
    try{
      await home();await ask('metadata');
      assert.equal(await p.getByRole('link',{name:/^Metadata\b/}).count(),0);
      await ask('Reg_Haemoglobin');
      assert.equal(await matches().getByRole('button',{name:'RKKP_DaMyDa.Reg_Haemoglobin',exact:true}).count(),1);
    }finally{await p.unroute(target)}
  }
});
test('Exact output identifiers open only the requested table, with or without the CSV extension',async()=>{
  for(const q of ['semantic_dictionary','registry_field_summaries.csv']){
    await home();await ask(q);
    const id=q.split('.')[0];
    const detail=await opened(matches().getByRole('link',{name:new RegExp(id)}));
    assert.equal(new URL(detail.url()).searchParams.get('table'),id);
    await detail.locator('.evidence-caption').first().waitFor();
    const expected=catalogue.tables.find(t=>t.id===id).represented_row_count;
    assert.ok(Number.isInteger(expected)&&expected>0);
    const caption=await detail.locator('.evidence-caption').first().innerText();
    assert.equal(Number(caption.match(/(\d+) matching screened rows/)[1]),expected);
    await detail.close();
  }
});
test('Replay the displayed registry citation without losing source, field, run or build',async()=>{
  await home();await ask('RKKP_DaMyDa.Reg_Haemoglobin');
  await matches().locator('[data-exact]').click();await p.locator('[data-ae-row]').click();
  await p.locator('.ae-preview').waitFor();
  const first=await opened(p.getByRole('link',{name:/Registry assessment/}));
  const copied=await first.locator('.evidence-caption code').first().innerText();
  assert.equal(copied,citation()+' / build '+entry.build_id);
  await first.close();
  await home();await ask(copied);
  const result=matches().getByRole('link',{name:/registry_field_summaries/});
  await result.waitFor();
  const detail=await opened(result);
  assert.equal(await detail.locator('.evidence-caption code').first().innerText(),copied);
  const body=await detail.locator('body').innerText();
  assert.match(body,/1 matching screened rows/);
  assert.match(body,/synthetic-unit/);
  assert.match(await detail.locator('[download]').first().textContent(),/all scopes/i);
  await detail.close();
  await p.goBack();
  assert.equal(await p.inputValue('#research-query'),copied);
  assert.equal(await p.evaluate(()=>document.activeElement.id),'research-query');
});
test('Legacy run citations cannot establish the originating build',async()=>{
  await home();await ask(citation());
  assert.match(await matches().innerText(),/build (unknown|unverified)/i);
  await matches().getByRole('link',{name:/registry_field_summaries/}).waitFor();
});
test('A table, source, or assessed absence retains exactly its scope at 320 px with double text',async()=>{
  await p.setViewportSize({width:320,height:820});
  try{
    for(const [table,source,field] of [
      ['semantic_dictionary'],
      ['column_profiles','RKKP_DaMyDa'],
      ['registry_field_summaries','RKKP_LYFO','Reg_Creatinin_mikmoll']
    ]){
      await home();
      await p.evaluate(()=>document.documentElement.style.fontSize='200%');
      const q=[table,source,field,entry.run_id,'build '+entry.build_id].filter(Boolean).join(' / ');
      await ask(q);
      const link=matches().getByRole('link',{name:new RegExp(table)});
      await link.waitFor();
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      await p.keyboard.press('Tab');
      assert.ok(await link.evaluate(n=>document.activeElement===n));
      const detail=await opened(link);
      assert.equal(await detail.locator('.evidence-caption code').first().innerText(),q);
      if(field)assert.match(await detail.locator('body').innerText(),/field absent/i);
      await detail.close();
    }
  }finally{await p.setViewportSize({width:1280,height:800})}
});
test('Foreign runs, different builds and unknown identifiers stop without a broader match',async()=>{
  for(const [q,reason] of [
    [citation().replace(entry.run_id,'OTHER-RUN'),/run/i],
    [citation()+' / build OTHER',/build/i],
    [citation().replace('registry_field_summaries','unknown_registry'),/table/i],
    [citation().replace('RKKP_DaMyDa','unlisted_source'),/source/i],
    [citation().replace('Reg_Haemoglobin','Reg_Haemoglobinx'),/field/i]
  ]){
    await home();await ask(q);
    await matches().getByText(/unverified citation|citation unavailable|unknown citation/i).first().waitFor();
    assert.match(await matches().innerText(),reason);
    assert.equal(await matches().locator('a,button').count(),0);
    assert.equal(p.url(),url+'DALYCARE_atlas.html');
  }
});
