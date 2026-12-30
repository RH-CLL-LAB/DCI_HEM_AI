// Synthetic software checks. No external dependencies for the Node regression suite.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const template=path.resolve(__dirname,'../inst/templates/atlas-evidence.js');

async function view(options={},alter=()=>{}){
  const rows={
    column_profiles:[{table_name:'Cloud',column_name:'Rise',column_type:'numeric',n_available:60,n_missing:0,median:90001}],
    registry_field_summaries:[
      {table_name:'Cloud',source_column:'Rise',summary_status:'published',kind:'numeric',denominator_n:40,n_valid:30,label:'Elevation'},
      {table_name:'Sky',source_column:'Rise',summary_status:'needs_person_key',kind:'numeric',denominator_n:null,label:'Elevation'}],
    atlas_temporal_coverage:[{table_name:'Cloud',date_column:'Start',event_meaning:'Event unresolved'}],
    atlas_temporal_coverage_years:[
      {table_name:'Cloud',date_column:'Start',year:2022,n_rows:60,count_privacy_status:'published',coverage_basis:'person_supported_complete_partition'},
      {table_name:'Sky',date_column:'Start',year:2024,n_rows:null,count_privacy_status:'withheld_partition_counts',coverage_basis:'person_supported_label_only'},
      {table_name:'Sky',date_column:'Start',year:null,n_rows:null,coverage_basis:'source_date_range'}],
    atlas_spatial_region_counts:[{table_name:'Cloud',region_column:'Place',region_code:'NW',region_name:'Northwest',n_rows:25,count_privacy_status:'published',count_basis:'person_supported_complete_partition'}],
    lab_npu_code_coverage:[{table_name:'Cloud',code_column:'Code',lab_code:null,n:null,value_privacy_status:'withheld_unvalidated_distribution'}],
    npu_reference_search:[{code:'NPU04998',label:'Example definition'}]
  };
  const index={schema_version:1,build_id:'test',sources:['Cloud','Sky'],fields:[[0,'Rise','Elevation'],[0,'RiseAlt','Elevation alternate'],[1,'Rise','Elevation'],[0,'<img onerror=bad>','']]};
  const directory={schema_version:2,build_id:'test',sources:[{table_name:'Cloud',load_status:'ok'},{table_name:'Sky',load_status:'unknown'}],
    tables:Object.keys(rows).map(id=>({id,title:id,status:'available',represented_row_count:rows[id].length}))};
  const registry=directory.tables.find(t=>t.id==='registry_field_summaries');
  registry.shards=[{fields:[['Cloud','Rise'],['Sky','Rise']]}];
  registry.decision_indices=[0,1];
  registry.authority=[
    {field_protection:'schema_only',effective_action:'cite_grouped',evidence_scope:'distribution',decision_reason:'Approved fictional groups'},
    {field_protection:'schema_only',effective_action:'abstain',evidence_scope:'unavailable',decision_reason:'Missing key'}
  ];
  alter({index,directory,rows});
  const window={DALYCARE_SEARCH:index,DALYCARE_DIRECTORY:directory,DALYCARE_OUTPUTS:{
    ensureDescriptor:async id=>directory.tables.find(t=>t.id===id),
    scanTable:async(id,q,page,progress,signal,{source,field,offset=0}={})=>{
      const all=rows[id].filter(r=>(!source||r.table_name===source)&&(!field||r.column_name===field||r.source_column===field)&&(!q||r.code===q));
      const found=all.slice(offset,offset+1);
      return {rows:found,total_matches:all.length,next_offset:offset+found.length,complete:true};
    },formatValue:v=>String(v),cancel(){}
  }};
  const root={innerHTML:'',addEventListener(){},removeEventListener(){},querySelector(){return null;},querySelectorAll(){return [];},contains(){return false;}};
  if(fs.existsSync(template))vm.runInNewContext(fs.readFileSync(template,'utf8'),{window,document:{},URLSearchParams,AbortController,clearTimeout,setTimeout});
  assert.equal(typeof window.AtlasEvidence?.mount,'function','Evidence catalogue must be mountable');
  const controller=window.AtlasEvidence.mount(root,options);
  await controller.ready;
  const html=root.innerHTML, snapshot=controller.snapshot();
  controller.destroy();
  return {html,snapshot};
}

test('typed field keys preserve the exact identity without prefix or cross-source matches',async()=>{
  for(const q of ['Cloud.Rise','Cloud / Rise','column_profiles.csv · Cloud / Rise']){
    const {html}=await view({mode:'fields',q});
    assert.match(html,/Cloud\.Rise</);assert.doesNotMatch(html,/Cloud\.RiseAlt|Sky\.Rise/);
  }
  const {html}=await view({mode:'fields',q:'Cloud.Ris'});
  assert.doesNotMatch(html,/Cloud\.Rise/);
  assert.match(html,/no match|no exact|no .*result/i);
});
test('unsafe characters stay text and stale search indexes fail closed',async()=>{
  assert.doesNotMatch((await view({mode:'fields'})).html,/<img /);
  const {html}=await view({mode:'fields'},({index})=>{index.build_id='other';});
  assert.match(html,/unavailable|mismatch|different build/i);assert.doesNotMatch(html,/Cloud\.Rise/);
});
test('coverage year selection preserves withholding and excludes regional and other year counts',async()=>{
  const {html,snapshot}=await view({mode:'coverage',year:'2024'});
  assert.match(html,/withheld/i);assert.doesNotMatch(html,/\b(0|60|25) (source )?records\b|Northwest/);
  assert.equal(snapshot.year,'2024');
  const other=await view({mode:'coverage',q:'Cloud / Place / NW'});
  assert.match(other.html,/Northwest/);assert.match(other.html,/25 (source )?records/);
});
test('an assessment without a matching decision never exposes counts',async()=>{
  for(const damage of [t=>delete t.authority,t=>t.decision_indices.reverse()]){
    const {html}=await view({mode:'measurements',q:'Rise'},({directory})=>damage(directory.tables.find(t=>t.id==='registry_field_summaries')));
    assert.match(html,/No registry counts approved/);
    assert.doesNotMatch(html,/40 (distinct )?people/);
  }
});
test('assessments retain people, separate unavailable denominators and traverse short pages',async()=>{
  const {html}=await view({mode:'measurements',q:'Rise'});
  assert.match(html,/40 (distinct )?people/);assert.match(html,/Sky\.Rise/);
  assert.match(html,/person.key|person.linkage/i);assert.doesNotMatch(html,/\b0 people|90001/);
});
test('registry previews keep withheld assessments separate from records and never advertise profiles for absent fields',async()=>{
  for(const status of ['withheld_privacy','field_absent']){
    const {html}=await view({mode:'audit',q:'Cloud.Rise',preview:JSON.stringify(['registry_field_summaries','Cloud / Rise'])},({rows})=>{
      Object.assign(rows.registry_field_summaries[0],{summary_status:status,denominator_n:null,n_valid:null});
    });
    assert.match(html,/Registry assessment · Cloud\.Rise/);
    assert.equal(html.includes('Record profile · Cloud.Rise'),status!=='field_absent');
    assert.doesNotMatch(html,/\b0 (?:distinct )?people|90001/);
  }
});
test('withheld record availability does not become zero in a field preview',async()=>{
  const {html}=await view({mode:'fields',q:'Cloud.Rise',preview:JSON.stringify(['column_profiles','Cloud / Rise'])},({rows})=>{
    Object.assign(rows.column_profiles[0],{availability_privacy_status:'withheld_partition_counts',n_available:null,n_missing:null});
  });
  assert.match(html,/Availability withheld/);
  assert.doesNotMatch(html,/\b0 (source|missing) records|90001/);
});
test('a pinned code can be found without inferring an observation from a withheld code row',async()=>{
  const {html}=await view({mode:'measurements',q:'npu04998'});
  assert.match(html,/Example definition/);assert.match(html,/reference only/i);assert.match(html,/item=NPU04998/);
  assert.doesNotMatch(html,/\b0 (source )?records\b/);
});
test('a missed continuation fails visibly without presenting incomplete rows as complete',async()=>{
  const {html}=await view({mode:'coverage'},({rows})=>{rows.atlas_temporal_coverage_years=null;});
  assert.match(html,/incomplete|could not|failed/i);assert.match(html,/Northwest/);
});
test('calendar comparisons cannot substitute unfiltered years for failed or regional lookups',async()=>{
  for(const params of [{q:'Unknown.Field'},{family:'Region'}]){
    const {html}=await view({mode:'coverage',source:'Cloud',compare:'Sky',...params});
    assert.doesNotMatch(html,/60 source records/);
  }
});
test('an exact source and its field remain reachable ahead of many related checks',async()=>{
  const many=({rows})=>{
    for(let i=0;i<30;i++)rows.atlas_date_quality_counts.push({table_name:'Cloud',date_column:'Start',quality_state:'check_'+i});
  };
  const alter=fixture=>{
    fixture.index.fields.push([0,'Start','First date']);
    fixture.rows.atlas_date_quality_counts=[];
    fixture.directory.tables.push({id:'atlas_date_quality_counts',status:'available'});
    many(fixture);
  };
  assert.match((await view({q:'Cloud'},alter)).html,/Source · Cloud/);
  assert.match((await view({q:'Cloud.Start'},alter)).html,/Field · First date/);
});
test('a range alone is explicitly withheld and cannot generate observations',async()=>{
  const {html}=await view({mode:'coverage',source:'Sky'},({rows})=>{
    rows.atlas_temporal_coverage_years=[{table_name:'Sky',date_column:'Start',coverage_basis:'source_date_range',year:1911,n_rows:9123}];
  });
  assert.doesNotMatch(html,/1911|9123/);assert.match(html,/range withheld|withheld.*range/i);
});

// Optional real-browser run. Set DALYCARE_EVIDENCE_FIXTURE to the synthetic site
// produced by tests/generate-production-site.R. Requires local Playwright and Chrome.
if(process.env.DALYCARE_EVIDENCE_FIXTURE)test('generated synthetic site · keyboard, return, reflow and exact destination contracts',async()=>{
  const {pathToFileURL}=require('node:url');
  const site=path.resolve(process.env.DALYCARE_EVIDENCE_FIXTURE);
  const dir=JSON.parse(fs.readFileSync(path.join(site,'DALYCARE_directory.js'),'utf8').split(' = ')[1].trim().slice(0,-1));
  assert.equal(dir.synthetic_validation,true);
  const base=pathToFileURL(site+path.sep).href;
  const browser=await require('playwright').chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--no-first-run']});
  try{
    const ctx=await browser.newContext({offline:true,serviceWorkers:'block'}),errors=[];
    await ctx.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
    ctx.on('page',p=>p.on('pageerror',err=>errors.push(String(err))));
    const page=await ctx.newPage();
    ctx.setDefaultTimeout(6000);
    const ready=p=>p.waitForFunction(()=>document.documentElement.dataset.atlasReady&& !/^Loading|^Searching/.test(document.querySelector('#load-state').textContent));
    await page.goto(base+'DALYCARE_clinical.html#overview/overview-summary');
    await ready(page);
    await page.evaluate(()=>{
      // Keep the shell's menu mounted so its resize handler still has a target.
      for(const child of document.body.children)child.style.display='none';
      document.body.insertAdjacentHTML('beforeend','<main id="evidence-test-host"></main>');
    });
    await page.addScriptTag({content:fs.readFileSync(template,'utf8')});
    const open=opts=>page.evaluate(async options=>{
      window.controller?.destroy();
      window.controller=window.AtlasEvidence.mount(document.querySelector('#evidence-test-host'),options);
      await window.controller.ready;
    },opts);
    const el=name=>page.locator('[data-ae-id="'+name+'"]');
    const body=()=>page.locator('body').innerText();
    const focus=()=>page.evaluate(()=>document.activeElement?.dataset.aeId);
    const route=async (name,expected)=>{
      const [tab]=await Promise.all([page.waitForEvent('popup'),page.getByRole('link',{name}).first().click()]);
      await ready(tab);
      await tab.waitForFunction(()=>document.querySelector('#detail-content')?.textContent.trim());
      assert.match(await tab.locator('#detail-content').innerText(),expected);
      await tab.close();
    };
    await open({mode:'fields'});
    await el('next').click();
    await page.waitForFunction(()=>window.controller.snapshot().page===1);
    await el('row-1').focus();
    await page.keyboard.press('Enter');
    await page.waitForSelector('.ae-preview');
    assert.equal(await focus(),'row-1');
    const saved=await page.evaluate(()=>window.controller.snapshot());
    assert.ok(saved.preview);
    await open(saved);
    assert.equal(await focus(),'row-1');
    await page.keyboard.press('Tab');await page.keyboard.press('Shift+Tab');
    assert.equal(await focus(),'row-1');
    await el('return-1').click();
    assert.equal(await focus(),'row-1');
    await page.keyboard.press('Tab');
    assert.equal(await focus(),'row-2');
    await el('q').fill('RKKP_DaMyDa.Reg_Creatinin_mikmoll');await el('q').press('Enter');
    await page.waitForFunction(()=>document.querySelectorAll('.ae-row').length===1);
    await el('row-0').click();
    await route(/Record profile · RKKP_DaMyDa/,/Available source records\s*20/i);
    await route(/Registry assessment · RKKP_DaMyDa/,/stored.unit|Stored unit/i);
    await route(/Meaning and provenance/,/Reg_Creatinin_mikmoll/);
    await route(/Years and regions/,/event_date/);
    await open({mode:'audit',q:'RKKP_DaMyDa.Reg_Haemoglobin'});
    assert.match(await body(),/20 distinct people/);
    await el('row-0').click();
    await route(/Registry assessment/,/20 distinct people/);
    await open({mode:'measurements',q:'Puls'});
    assert.equal(await page.locator('.ae-row').count(),3);
    await el('row-0').click();
    await page.waitForSelector('.ae-preview');
    assert.match(await page.locator('.ae-preview').innerText(),/SP_VitaleVaerdier\.displayname = Puls with SP_VitaleVaerdier\.meas_value\b/);
    await route(/Record profile · SP_VitaleVaerdier\.displayname/,/SP_VitaleVaerdier\.displayname/);
    await route(/Record profile · SP_VitaleVaerdier\.meas_value\b/,/SP_VitaleVaerdier\.meas_value\b/);
    await open({mode:'measurements',q:'NPU04998'});
    assert.match(await body(),/withheld/);
    await route(/Pinned definition/,/NPU04998/);
    await open({mode:'coverage',source:'RKKP_LYFO',compare:'RKKP_DaMyDa',year:'2024'});
    const comparison=await page.locator('.ae-compare').innerText();
    assert.match(comparison,/20 source records/);assert.match(comparison,/10 source records/);
    assert.doesNotMatch(comparison,/2025/);
    await el('row-0').click();
    await route(/Year evidence/,/2024/);
    await open({mode:'coverage',q:'RKKP_DaMyDa / Region / 1084'});
    await el('row-0').click();
    await route(/Region evidence/,/Capital Region/);
    for(const mode of ['sources','measurements','coverage','audit','fields']){
      await open({mode});await el('row-0').click();await page.waitForSelector('.ae-preview');
      for(const width of [320,390,1280])for(const zoom of [100,200]){
        await page.setViewportSize({width,height:820});
        const overflow=await page.evaluate(size=>{
          document.documentElement.style.fontSize=size+'%';
          return document.documentElement.scrollWidth-innerWidth;
        },zoom);
        assert.ok(overflow<=1,mode+' '+width+' '+zoom+'% root text overflow '+overflow);
      }
    }
    assert.deepEqual(errors,[]);
  }finally{await browser.close();}
});
