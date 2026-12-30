// ATLAS_TEST_SITE must name an extracted synthetic single73 export. Run with node --test.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const failures=[];
let browser,page,url;
before(async()=>{
  assert.ok(process.env.ATLAS_TEST_SITE,'Set ATLAS_TEST_SITE to a synthetic export');
  const root=fs.realpathSync(process.env.ATLAS_TEST_SITE);
  const entry=fs.readFileSync(path.join(root,'DALYCARE_entry.js'),'utf8');
  const meta=JSON.parse(entry.split(' = ')[1].trim().slice(0,-1));
  assert.equal(meta.synthetic_validation,true);
  console.log('Navigation benchmark for synthetic build',meta.build_id);
  const prefix=pathToFileURL(root+path.sep).href;
  url=prefix+'DALYCARE_atlas.html';
  browser=await chromium.launch({channel:'chrome',headless:true,
    args:['--disable-background-networking','--disable-sync','--no-first-run']});
  page=await browser.newPage({offline:true,serviceWorkers:'block'});
  page.setDefaultTimeout(4500);
  page.on('pageerror',err=>failures.push(String(err)));
  await page.route('**/*',route=>{
    if(route.request().url().startsWith(prefix))return route.continue();
    failures.push('Request outside synthetic site');
    return route.abort();
  });
});
after(async()=>{await browser?.close();assert.deepEqual(failures,[])});

const button=name=>page.getByRole('button',{name,exact:true});
const first=()=>page.locator('[data-topic]').first();
const press=key=>page.keyboard.press(key);
const focused=el=>el.evaluate(n=>document.activeElement===n);
const inView=el=>el.evaluate(n=>{
  const r=n.getBoundingClientRect();
  return r.width>0 && r.height>0 && r.top>=-1 && r.top<innerHeight && r.left>=-1 && r.right<=innerWidth+1;
});
async function home(width,height,size){
  await page.goto('about:blank');
  await page.setViewportSize({width,height});
  await page.goto(url);
  await page.evaluate(percent=>document.documentElement.style.fontSize=percent+'%',size);
  await page.locator('#research-query').waitFor();
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
}
async function skip(){
  await press('Tab');
  assert.match(await page.locator(':focus').innerText(),/skip to evidence/i);
  await press('Enter');
}
async function tabsTo(target,fromSkip=false){
  for(let n=1;n<=40;n++){
    await press('Tab');
    if(fromSkip && n===1)assert.ok(await focused(page.locator('#research-query')),'Search one Tab from activated Skip');
    if(await focused(target))return n;
  }
  assert.fail('Target not reached in 40 Tabs');
}
const layouts=[[1280,800,100],[390,844,100],[320,820,200]];
for(const layout of layouts){
  const tag=layout.join('/');
  test('Keyboard path after Skip and exact Back focus at width/height/root % '+tag,async()=>{
    await home(...layout);await skip();
    const direct=await tabsTo(page.locator('[data-topic=compare]').first(),true);
    await home(...layout);await skip();
    const filter=button('Myeloma');
    const toFilter=await tabsTo(filter,true);
    await press('Enter');
    assert.equal(await first().getAttribute('data-topic'),'compare','Filtered target must be the kidney comparison');
    const heading=await page.locator(':focus').innerText();
    const y=Math.round((await first().boundingBox()).y);
    const toResult=await tabsTo(first());
    console.log(tag,{direct,toFilter,toResult,total:toFilter+toResult,heading,y});
    assert.ok(await inView(first()),'The first topic is visible when focused');
    await press('Enter');
    await page.locator('[data-view=topic]').waitFor();
    await page.goBack();
    assert.ok(await focused(first())&&await inView(first()),'Back from the topic restores the exact result');
    await page.goBack();
    assert.ok(await focused(filter)&&await inView(filter),'Back from the filter restores Myeloma');
    assert.ok(toFilter+toResult<=6,'Myeloma filter → kidney topic takes at most six Tabs after Skip');
    assert.equal(toResult,1);
    assert.ok(y>=-1 && y<layout[1],'First result visible immediately after filtering');
    assert.ok(direct<=21,'Avoid increasing the direct route cost');
  });
  test('Disease changes and reselection focus results at '+tag,async()=>{
    await home(...layout);
    for(const [name,count] of [['CLL',7],['Myeloma',8],['Lymphoma',7],['All diseases',22]]){
      for(let repeat=0;repeat<2;repeat++){
        const filter=button(name);
        await filter.press('Enter');
        assert.equal(await filter.getAttribute('aria-pressed'),'true');
        const topics=page.locator('[data-topic]');
        assert.equal(await topics.count(),count);
        if(name!=='All diseases'){
          assert.equal(await page.getByRole('button',{name:new RegExp(name,'i')}).and(topics).count(),count);
        }
        const head=page.getByRole('heading').and(page.locator(':focus'));
        assert.equal(await head.count(),1,name+' filter should focus a results heading');
        assert.match(await head.innerText(),name==='All diseases'?/disease|topics|questions/i:new RegExp(name,'i'));
        assert.ok(await inView(head),name+' results heading in view');
        await press('Tab');
        assert.ok(await focused(first())&&await inView(first()),name+' first topic on next Tab');
      }
    }
  });
}
test('Opening screen keeps the synthetic notice and at least 21 complete rows',async()=>{
  await home(1280,800,100);
  const status=page.locator('#entry-status');
  assert.match(await status.innerText(),/synthetic/i);
  assert.ok(await inView(status));
  const visible=await page.locator('[data-topic]').evaluateAll(nodes=>nodes.filter(n=>{
    const r=n.getBoundingClientRect();
    return r.top>=0 && r.bottom<=innerHeight && r.height>0 && r.width>0;
  }).length);
  console.log('Complete topics at 1280 × 800',visible);
  assert.ok(visible>=21);
});
test('Distinct measurement control names and destinations',async()=>{
  await home(1280,800,100);
  const controls=page.getByRole('button',{name:/measurement/i});
  assert.equal(await controls.count(),2);
  // Query accessible names via Playwright, independent of decorative text or icons.
  const names=[],destinations=[];
  for(const i of [0,1]){
    const control=controls.nth(i);
    names.push((await control.ariaSnapshot()).split('\n')[0]);
    await control.click();
    destinations.push(await page.locator('#workspace').getAttribute('data-view'));
    await page.goBack();
    assert.ok(await focused(control),'Back to the originating measurement control');
  }
  console.log('Measurement routes',names,destinations);
  assert.notEqual(names[0],names[1]);
  assert.deepEqual(destinations.sort(),['domain','evidence']);
});
