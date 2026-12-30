// ATLAS_TEST_SITE must be an extracted synthetic runner export. No server or network.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
assert.ok(process.env.ATLAS_TEST_SITE,'Set ATLAS_TEST_SITE to a synthetic six- or 73-source export.');
const root=fs.realpathSync(process.env.ATLAS_TEST_SITE);
const read=file=>fs.readFileSync(path.join(root,file),'utf8');
const localObject=file=>{
  const script=read(file);
  return JSON.parse(script.slice(script.indexOf('{'),script.lastIndexOf('}')+1));
};
const entry=localObject('DALYCARE_entry.js');
assert.equal(entry.synthetic_validation,true);
const catalogue=JSON.parse(read('metadata/catalog.json'));
assert.equal(catalogue.synthetic_validation,true);
assert.equal(catalogue.build_id,entry.build_id);
assert.equal(catalogue.run_id,entry.run_id);
const registration=localObject('table-descriptors/registry_field_summaries.js');
assert.equal(registration.build_id,entry.build_id);
const descriptor=registration.table;
assert.equal(descriptor.id,'registry_field_summaries');

// Exercise the actual browser lookup from this build with no external APIs.
const context={window:{},document:{}};
vm.runInNewContext(read('atlas-evidence.js'),context,{timeout:2000});
const lookup=context.window.AtlasEvidence.registryAuthority;
assert.equal(typeof lookup,'function');
test('every exact registry decision agrees across the shipped browser, typed rows and catalogue',()=>{
  const rows=descriptor.shards.flatMap(shard=>{
    assert.match(shard.src,/^output-shards\/registry_field_summaries-[a-zA-Z0-9_-]+\.js$/);
    const data=localObject(shard.src);
    assert.equal(data.build_id,entry.build_id);
    const records=JSON.parse(data.rows_json);
    assert.deepEqual(records.map(r=>[r.table_name,r.source_column]),shard.fields);
    return records;
  });
  const assessments=catalogue.registry.assessments;
  assert.ok(assessments.length>0);
  assert.equal(assessments.length,rows.length);
  const observed=new Set();
  for(const [i,a] of assessments.entries()){
    const r=rows[i];
    assert.deepEqual([r.table_name,r.source_column],[a.table_name,a.source_column]);
    const {field_protection,effective_action,decision_reason,evidence_scope}=a;
    assert.deepEqual(lookup(descriptor,r.table_name,r.source_column),
      {field_protection,effective_action,decision_reason,evidence_scope});
    observed.add(effective_action);
    if(field_protection!=='schema_only')assert.equal(effective_action,'abstain');
    if(effective_action==='abstain'){
      assert.equal(evidence_scope,'unavailable');
      for(const field of ['denominator_n','n_valid','n_missing','n_invalid','n_conflicting','n_unrecognised'])
        assert.ok(r[field]==null);
      assert.equal(r.category_counts_json,'[]');
      if(r.contract_version==='registry-summary-v2')assert.equal(r.numeric_groups_json,'[]');
    }else if(effective_action==='cite_assessed_counts'){
      assert.equal(evidence_scope,'assessed_counts_only');
      assert.equal(r.n_valid,0);
    }else{
      assert.equal(effective_action,'cite_grouped');
      assert.equal(evidence_scope,'distribution');
      assert.equal(r.summary_status,'published');
    }
  }
  assert.deepEqual(observed,new Set(['abstain','cite_grouped','cite_assessed_counts']));
});

test('missing, duplicate, inconsistent and ambiguous approvals all abstain',()=>{
  const rule={field_protection:'schema_only',effective_action:'cite_grouped',evidence_scope:'distribution',decision_reason:'Approved groups.'};
  const table={shards:[{fields:[['One','A'],['Two','B']]},{fields:[['Two','A']]}],
    authority:[rule,{...rule,effective_action:'cite_assessed_counts',evidence_scope:'assessed_counts_only'},
      {field_protection:'protected_field',effective_action:'abstain',evidence_scope:'unavailable',decision_reason:'Identity only.'}],
    decision_indices:[0,1,2]};
  const action=(t,s='One',f='A')=>lookup(t,s,f).effective_action;
  assert.equal(action(table),'cite_grouped');
  assert.equal(action(table,'Two','B'),'cite_assessed_counts');
  assert.equal(action(table,'Two','A'),'abstain');
  assert.equal(action(table,'One','B'),'abstain');
  for(const t of [null,{}, {...table,decision_indices:[0]}, {...table,decision_indices:[3,0,1]},
    {...table,shards:[{fields:[['One','A'],['One','A'],['Two','A']]}]}])assert.equal(action(t),'abstain');
  for(const change of [{field_protection:'protected_field'},{field_protection:'unknown'},{decision_reason:''},
    {evidence_scope:'assessed_counts_only'},{effective_action:'invented'}]){
    assert.equal(action({...table,authority:[{...rule,...change},...table.authority.slice(1)]}),'abstain');
  }
});
