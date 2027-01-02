// Standalone tests. Optionally point I25_TEST_SITE at a fresh *fictional* Atlas site
// to exercise the shipped reader, policy, descriptors and shards in memory.
'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const kit=require('./i25-evidence.js');
const entry={schema_version:1,run_id:'fictionRun',build_id:'fictionBuild',synthetic_validation:true};
const directory={...entry,schema_version:2,minimum_cell_count:5,tables:[]};

test('refuse stale, incomplete and conflicting identities',()=>{
  const ok='?run=fictionRun&build=fictionBuild';
  assert.ok(kit.identity(entry,directory,ok));
  assert.ok(kit.identity(entry,directory,''));
  for(const query of [ok+'&run=fictionRun','?run=fictionRun','?build=wrong&run=fictionRun'])assert.ok(!kit.identity(entry,directory,query));
  for(const changes of [{run_id:'another'},{minimum_cell_count:3},{synthetic_validation:false},{build_id:'other'}])
    assert.ok(!kit.identity(entry,{...directory,...changes},ok));
});
test('hold or absent evidence never becomes a numerical distribution',()=>{
  const reader={registryResource:async()=>{},ensureDescriptor:async()=>({status:'not_produced'})};
  return assert.rejects(kit.registry({...directory,tables:[{id:'registry_field_summaries'}]},reader,{}));
});
test('a repeating locator or unsupported row fails the whole result',async()=>{
  const table={status:'available',id:'registry_field_summaries',represented_row_count:2};
  const r={contract_version:'registry-summary-v2',table_name:'Cloud',source_column:'Rise'};
  const reader={ensureDescriptor:async()=>table,scanTable:async()=>({next_offset:2,total_matches:2,complete:true,rows:[r,r]})};
  const dir={...directory,tables:[table]};
  const guard={DALYCARE_REGISTRY_BUILD_ID:directory.build_id,DALYCARERegistryV2:{validate:r=>r}};
  await assert.rejects(kit.registry(dir,reader,guard));
  reader.scanTable=async()=>({rows:[r],next_offset:0,total_matches:2,complete:true});
  await assert.rejects(kit.registry(dir,reader,guard));
});
test('do not treat a longer code as an exact match to a shorter code',async()=>{
  const table={status:'available',id:'npu_reference_search',complete:true};
  const reader={ensureDescriptor:async()=>table,scanTable:async()=>({rows:[{code:'NPU01003'}],complete:true,total_matches:1})};
  const result=await kit.search({...directory,tables:[table]},reader,'npu0100',0);
  assert.equal(result.rows.length,0);
});
test('do not combine hash navigation and pinned table selectors',()=>{
  const source=fs.readFileSync(path.join(__dirname,'i25-evidence.js'),'utf8');
  assert.doesNotMatch(source,/url\('DALYCARE_clinical\.html'\)\+'#/);
});
test('terms must reference the exact code, label and source shard',async()=>{
  const row={code:'NPU00001',label:'Cloud',shard:'s0001'};
  const item={id:'npu_display_dictionary',status:'available'};
  const d={...directory,tables:[item]};
  const r={ensureDescriptor:async()=>item,loadShard:async()=>[{code:'NPU00002',label:'Cloud'}]};
  await assert.rejects(kit.definition(d,r,row));
  r.loadShard=async()=>[{...row,label:'Another'}];
  await assert.rejects(kit.definition(d,r,row));
  r.loadShard=async()=>[row,row];
  await assert.rejects(kit.definition(d,r,row));
  r.loadShard=async()=>[row];assert.equal((await kit.definition(d,r,row)).code,row.code);
});
test('distinguish nearest-rank bands, open tails and unresolved measurements',()=>{
  assert.equal(kit.band({lower:5,upper:10}),'5 ≤ x < 10');
  assert.equal(kit.band({lower:10,upper:null}),'x ≥ 10');
  assert.equal(kit.band({lower:null,upper:10}),'x < 10');
  assert.match(kit.spread({iqr_lower:0,iqr_upper:null}),/upper bound unavailable/i);
  assert.match(kit.spread({iqr_lower:2,iqr_upper:7}),/2 to 7/);
  const a={evidence_file:'current panel: vital_descriptors',mapping_status:'reviewed_display_label'};
  assert.ok(kit.isCurrent(a));
  assert.ok(!kit.isCurrent({...a,mapping_status:'saved_definition_inventory_unassessed'}));
  assert.ok(!kit.isCurrent({...a,evidence_file:'reference'}));
});
const site=process.env.I25_TEST_SITE;
test('fictional site reads actual browser assets through current-script registration',{skip:!site},async()=>{
  const win={},document={createElement:()=>({remove(){}})};
  const context=vm.createContext({window:win,document,URLSearchParams,TextEncoder,TextDecoder,setTimeout,clearTimeout});
  const run=name=>vm.runInContext(fs.readFileSync(path.join(site,name),'utf8'),context);
  run('DALYCARE_entry.js');assert.equal(win.DALYCARE_ENTRY.synthetic_validation,true);
  run('DALYCARE_directory.js');const d=win.DALYCARE_DIRECTORY;
  assert.ok(kit.identity(win.DALYCARE_ENTRY,d,''));
  document.head={appendChild(script){queueMicrotask(()=>{
    document.currentScript=script;
    run(script.src);document.currentScript=null;script.onload();
  });}};
  run('atlas-reader.js');const reader=win.DALYCARE_OUTPUTS;
  const reg=await kit.registry(d,reader,win);
  assert.ok(reg.length>0);
  assert.ok(reg.every(r=>r.summary_status==='published'||!r.groups.length&&!r.categories.length));
  const terms=await kit.search(d,reader,'NPU01003',0);
  assert.equal(terms.rows.length,1);
  const official=await kit.definition(d,reader,terms.rows[0]);
  assert.equal(official.code,'NPU01003');
  const vitals=await kit.vitals(d,reader);
  assert.ok(vitals.every(r=>r.data_shape==='long_descriptor_table'&&r.value_column&&reader.measurementLink(r)));
});
