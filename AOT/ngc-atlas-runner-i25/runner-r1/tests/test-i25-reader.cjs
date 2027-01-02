// Fictional browser inputs. Uses the shipped templates, with no site or network.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const run='runX',build='buildX',source='Cloud',field='Rise',table='column_profiles';
const fixture=()=>({
  DALYCARE_ENTRY:{schema_version:1,build_id:build,run_id:run,synthetic_validation:true},
  DALYCARE_DIRECTORY:{schema_version:2,build_id:build,run_id:run,synthetic_validation:true,
    tables:[table,'semantic_dictionary'].map(id=>({id,title:id,status:'available',shards:[{fields:[[source,field]]}]})),
    sources:[{table_name:source}]},
  DALYCARE_SEARCH:{schema_version:1,build_id:build,sources:[source],fields:[[0,field],[0,'Reading']]}
});
function script(name,window,document={}){
  const file=path.join(__dirname,'../inst/templates/atlas-'+name+'.js');
  vm.runInNewContext(fs.readFileSync(file,'utf8'),{window,document,URLSearchParams,TextEncoder,AbortController,
    setTimeout,clearTimeout,queueMicrotask,location:window.location,history:window.history,matchMedia:window.matchMedia},{filename:file});
}
function desk(state){
  const events={},nodes={};
  const get=id=>nodes[id]??={id,innerHTML:'',isConnected:true,dataset:{},hidden:false,focus(){},scrollIntoView(){},
    before(){},append(){},querySelector:get,addEventListener:(k,fn)=>events[id+k]=fn};
  const document={getElementById:get,querySelector:get,querySelectorAll:()=>[],createElement:get,
    body:{classList:{add(){}}},head:{appendChild:tag=>queueMicrotask(tag.onload)}};
  const history={state,pushState(s){this.state=s},replaceState(s){this.state=s}};
  const window={...fixture(),history,location:{hash:''},matchMedia:()=>({addEventListener(){}}),
    addEventListener:(k,fn)=>events[k]=fn,DALYCARE_OUTPUTS:{ensureDescriptor:async id=>window.DALYCARE_DIRECTORY.tables.find(t=>t.id===id)}};
  script('workspace',window,document);
  const html=()=>get('workspace').innerHTML;
  return {history,html,verified:()=>get('ws-citation').innerHTML,back:s=>events.popstate({state:s}),
    ask(q){get('research-query').value=q;events.workspacesubmit({target:get('ws-form'),preventDefault(){}})},
    click(label){
      const el=html().match(/<button[^>]*>[^<]+/g).find(x=>x.includes(label));
      assert.ok(el,'Missing button '+label);
      events.workspaceclick({target:{closest:s=>s==='button[data-act]'?{dataset:{act:el.match(/data-act="(\d+)"/)[1]}}:null}});
    },
    check(){events.workspacechange({target:{dataset:{progress:'1'},matches:()=>true,checked:true}})},
    note:()=>html().match(/<pre id="study-note">([^<]+)<\/pre>/)?.[1]};
}
test('New example starts empty while Resume, Back and reload respect the study instance',()=>{
  const d=desk();
  d.click('data-study="renal"');d.check();
  const first=d.history.state;
  d.click('>Studies');d.click('data-resume');
  assert.match(d.html(),/data-progress="1" checked/);
  d.click('>Studies');d.click('data-study="renal"');
  assert.match(d.html(),/0 of 4 steps reviewed/);
  assert.doesNotMatch(d.html(),/data-progress="\d+" checked/);
  d.back(first);
  assert.match(d.html(),/data-progress="1" checked/);
  const fresh=desk(first);
  assert.match(fresh.html(),/selection expired/);
  fresh.click('>Studies');fresh.click('data-study="renal"');
  assert.match(fresh.html(),/0 of 4 steps reviewed/);
});
test('English and Danish timing clues preserve the milestone, including reversed pairs',()=>{
  for(const [phrase,clue] of [
    ['creatinine before second-line treatment',/before treatment line 2/i],
    ['creatinine before 2nd line',/before treatment line 2/i],
    ['creatinine before cycle 2',/before treatment cycle 2/i],
    ['before cycle 2, creatinine',/before treatment cycle 2/i],
    ['creatinine after the second treatment cycle',/after treatment cycle 2/i],
    ['creatinine before the end of treatment',/before treatment end/i],
    ['creatinine after treatment cessation',/after treatment cessation/i],
    ['treatment cessation before creatinine',/after treatment cessation/i],
    ['kreatinin før 2. behandlingscyklus',/before treatment cycle 2/i],
    ['kreatinin før 2.linjebehandling',/before treatment line 2/i],
    ['kreatinin efter andenlinjebehandling',/after treatment line 2/i],
    ['kreatinin før behandlingsophør',/before treatment cessation/i],
    ['kreatinin efter afslutning af behandling',/after treatment end/i],
    ['kreatinin før afslutningen af behandlingen',/before treatment end/i],
    ['kreatinin før anden dosis',/before treatment dose 2/i]
  ]){
    const d=desk();d.ask('myeloma '+phrase);
    assert.match(d.html(),clue,phrase);
    d.click('data-topic="compare"');assert.match(d.html(),clue);
    d.click('data-study="renal"');const note=d.note();
    assert.match(note,clue,phrase);
    assert.doesNotMatch(d.html(),/before first actual|baseline|actual first administration|kidney function before treatment/i);
    assert.doesNotMatch(JSON.stringify(d.history.state),/creatin|kreatin|treatment|cycle/i);
    d.click('data-check');d.click('data-resume');assert.equal(d.note(),note);
  }
});
test('Milestones apply to the requested endpoint only. Unknown text stays out of portable notes',()=>{
  for(const [q,topic,id,pattern] of [
    ['lymphoma treatment cessation after infection','infection','lyfo',/before treatment cessation/i],
    ['lymfom infektion efter anden behandlingscyklus','infection','lyfo',/after treatment cycle 2/i],
    ['CLL response after treatment ends','response','cll',/response after treatment end/i],
    ['myeloma orbitMarker creatinine after treatment cessation','compare','renal',/after treatment cessation/i]
  ]){
    const d=desk();d.ask(q);d.click('data-topic="'+topic+'"');d.click('data-study="'+id+'"');
    assert.match(d.note(),pattern,q);assert.doesNotMatch(d.note(),/orbitMarker/i);
  }
});
test('Ambiguous anchors and competing clauses never become a first-administration study',()=>{
  for(const phrase of ['before or after treatment','before cycle 2 or cycle 3','before treatment ends or starts',
    'before treatment or discharge','after treatment before relapse','before another treatment','før næste behandling']){
    const d=desk();d.ask('myeloma creatinine '+phrase);
    d.click('data-topic="compare"');d.click('data-study="renal"');
    assert.match(d.note(),/unresolved|unverified/i);
    assert.doesNotMatch(d.html(),/Matched topic · Creatinine before treatment|before first actual|baseline|actual first administration|kidney function before treatment/i,phrase);
  }
});
test('Conventional pairs still distinguish the example from the requested order',()=>{
  for(const [q,order] of [['kreatinin før behandling','before'],['treatment before creatinine','after']]){
    const d=desk();d.ask('myeloma '+q);d.click('data-topic="compare"');d.click('data-study="renal"');
    assert.match(d.note(),new RegExp('Matched topic · Creatinine '+order+' treatment'));
    assert.equal(/Different order/.test(d.note()),order==='after');
  }
});
const link=scope=>'DALYCARE_outputs.html?'+new URLSearchParams(scope);
test('Ordinary citations carry both identities through table, source, field and Home replay',async()=>{
  for(const scope of [{table},{table,source},{table,source,field},{table:'semantic_dictionary'}]){
    const href=link({...scope,run,build});
    for(const text of [[...Object.values(scope),run,'build '+build].join(' / '),href]){
      const d=desk();d.ask(text);await new Promise(setImmediate);
      assert.ok((d.html()+d.verified()).replaceAll('&amp;','&').includes('href="'+href+'"'),text);
    }
  }
  for(const bad of [{table,run},{table,build},{table,run,build:'stale'},{table,field,run,build}]){
    const d=desk();d.ask(link(bad));assert.match(d.html(),/Unverified citation/);
  }
  const d=desk();d.ask([table,run].join(' / '));assert.match(d.html(),/build unverified/);
});
function route(query='',hash=''){
  const window={...fixture(),location:{search:'?'+query,hash},addEventListener(){}};
  // Skip startup. route() is the shell's public parser.
  window.DALYCARE_SEARCH.build_id='skip';
  script('shell',window,{getElementById:()=>({setAttribute(){}})});
  return window.DALYCARE_SHELL.route();
}
test('Any stale, split, partial, duplicated or conflicting pinned selector fails closed',()=>{
  const valid=new URLSearchParams({table,source,field,run,build}).toString();
  for(const bad of ['table='+table+'&run='+run,'table='+table+'&build='+build,valid.replace(run,'old'),valid.replace(build,'old'),
    valid+'&field='+field,valid+'&source=Sky',valid+'&table='+table,valid+'&run='+run,valid+'&q=a',
    'run='+run+'&build='+build,'table='+table+'&field='+field+'&run='+run+'&build='+build]){
    assert.ok(route(bad).invalid,bad);
  }
  for(const hash of ['#variables?build=old','#variables?source=Sky','#variables?field=Rise','#variables?table=other','#variables?run='+run,'#build=old','#registries/reg-other']){
    assert.ok(route(valid,hash).invalid,hash);
  }
  assert.ok(route('table='+table+'&run='+run,'#variables?build='+build).invalid);
  assert.equal(route(valid).invalid,undefined);
  assert.equal(route('table='+table+'&source='+source+'&field='+field).invalid,undefined);
  assert.equal(route('table=semantic_dictionary&run='+run+'&build='+build).invalid,undefined);
  const m={table:'semantic_dictionary',source,field,item:'sample'};
  assert.equal(route(new URLSearchParams(m)).measurement.item,m.item);
  const full={...m,run,build,descriptor:'Fictional',value_column:'Reading'};
  assert.equal(route(new URLSearchParams(full)).measurement.descriptor,full.descriptor);
  assert.ok(route(new URLSearchParams({...m,run,build})).invalid);
});
const reference='npu_reference_search',dictionary='npu_display_dictionary',usage='lab_npu_code_coverage';
function laboratory(){
  const window=fixture(),assets=new Map(),reads=[];
  window.DALYCARE_DIRECTORY.tables=[];
  function add(id,rows){
    const bytes=Buffer.byteLength(JSON.stringify(rows)),name='output-shards/'+id+'-fiction.js';
    assets.set(name,{schema_version:1,build_id:build,table_id:id,shard_id:'fiction',rows_json:JSON.stringify(rows)});
    window.DALYCARE_DIRECTORY.tables.push({id,title:id,status:'available',provenance:id===dictionary?'project_reference':'csv_run',
      columns:Object.keys(rows[0]).map(key=>({key,type:typeof rows[0][key]})),
      shards:[{id:'fiction',rows:rows.length,bytes,src:name}]});
  }
  const definitions=[
    {code:'NPU01234',label:'Padded',status:'active',definition:'Fictional term'},
    {code:'NPU1234',label:'Short',status:'reviewed_legacy_reference',definition:'Previous fictional term'},
    {code:'NPU12345',label:'Long',status:'active',definition:'Term mentions NPU1234'}
  ];
  add(reference,definitions.map(({code,label,definition})=>({code,label,terms:definition,shard:'fiction'})));
  add(dictionary,definitions);
  add(usage,[{table_name:source,code_column:field,lab_code:'NPU1234',value_privacy_status:'withheld',count_privacy_status:'withheld',n:501},
    {table_name:source,code_column:field,lab_code:'NPU12345',value_privacy_status:'published',count_privacy_status:'published',n:57}]);
  const document={createElement:()=>({remove(){}}),head:{appendChild(tag){
    reads.push(tag.src);document.currentScript=tag;
    window.DALYCARE_OUTPUTS.register(assets.get(tag.src));document.currentScript=null;
  }}};
  for(const name of ['reader','evidence','topic'])script(name,window,document);
  return {window,reads,definitions,reader:window.DALYCARE_OUTPUTS,
    async lookup(q){
      const el={addEventListener(){},removeEventListener(){},querySelector(){return null},contains(){return false}};
      const c=window.AtlasEvidence.mount(el,{mode:'measurements',q});
      await c.ready;c.destroy();return el.innerHTML;
    },
    render(id,rows){
      const target={querySelectorAll:()=>[]};
      const table=window.DALYCARE_DIRECTORY.tables.find(t=>t.id===id)||{id,title:id,columns:[]};
      window.DALYCARE_TOPIC.renderTable({table,result:{rows,total_matches:rows.length},esc:String,format:window.DALYCARE_OUTPUTS.formatValue,target});
      return target.innerHTML;
    }};
}
test('Exact NPU tokens never match a prefix, a padded alternative or a cross-reference',async()=>{
  const {reader,reads}=laboratory();
  for(const id of [reference,dictionary])for(const code of ['NPU01234','NPU1234','NPU12345','NPU123','NPU123456']){
    const result=await reader.scanTable(id,' '+code.toLowerCase()+' ',0);
    assert.deepEqual(Array.from(result.rows,r=>r.code),[7,8].includes(code.length)?[code]:[]);
  }
  assert.equal(reads.length,2);
  assert.equal((await reader.scanTable(reference,'fictional',0)).total_matches,2);
  for(const [text,n] of [['NPU1234',1],['npu1234 and NPU01234',2],['XNPU1234',0],['NPU1234y',0],['NPU123456',0]]){
    const d=desk();d.ask(text);
    assert.equal(d.html().match(/data-code/g)?.length||0,n,text);
  }
});
test('Local grouping, observed code status and the fallback reference remain independent',async()=>{
  const {lookup,render,definitions,reader}=laboratory();
  const short=await lookup('npu1234');
  assert.match(short,/Short/);assert.match(short,/legacy reference/i);
  assert.doesNotMatch(short,/Padded|Long|501|Pinned definition/i);
  const padded=await lookup('NPU01234');
  assert.match(padded,/Padded/);assert.doesNotMatch(padded,/Short|legacy reference|57 source records/i);
  const long=await lookup('NPU12345');
  assert.match(long,/Long/);assert.match(long,/57 source records/);
  const fallback=render(dictionary,[definitions[1]]);
  assert.match(fallback,/legacy reference/i);assert.doesNotMatch(fallback,/Official definition|pinned release/i);
  assert.match(render(dictionary,[definitions[0]]),/Reference definition/);
  assert.match(render('npu_detective_code_inventory',[{}]),/local (clinical )?grouping/i);
  const hidden=render(usage,(await reader.scanTable(usage,'',0)).rows.slice(0,1));
  assert.doesNotMatch(hidden,/501|NPU1234/);
});
test('Grouped registry intervals label Q1, median, Q3 and open IQR bounds without estimating points',()=>{
  const {window,render}=laboratory();
  window.DALYCARERegistryV2={validate:()=>({groups:[{band_id:'A',lower:0,upper:10,n:12},{band_id:'B',lower:10,upper:null,n:12}]})};
  const r={contract_version:'registry-summary-v2',kind:'numeric',summary_status:'published',table_name:source,source_column:field,
    p25_band:'A',median_band:'A',p75_band:'B',iqr_lower:0,iqr_upper:null,unit_status:'verified',unit_code:'fictional'};
  const html=render('registry_field_summaries',[r]);
  assert.match(html,/Q1.*Median.*Q3/i);assert.match(html,/IQR.*(upper bound|open)/i);
  assert.doesNotMatch(html,/0 to Not released/i);
});
