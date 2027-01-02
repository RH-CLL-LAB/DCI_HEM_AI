// node validate-codes.mjs. No connection string, external inputs or event export.
import {PGlite} from "./engine.mjs";
import {spawnSync} from "node:child_process";
import {existsSync, readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";

const root=fileURLToPath(new URL(".",import.meta.url));
const query=readFileSync(new URL("code-query.sql",import.meta.url),"utf8");
const fields=["source","field","system","edition","period","section","item","records","people",
  "record_denominator","person_denominator","distinct_codes","distinct_denominator","well_formed_records"];
const expectedSizes={
  base:18,single:9,mixed:22,all_missing:16,record_only:18,people_only:18,at_floor:18,
  record_projection:18,people_projection:18,exact_floor:18
};
function reference(){
  const local="C:/Program Files/R/R-4.3.1/bin/Rscript.exe";
  const executable=process.env.RSCRIPT || (existsSync(local)?local:"Rscript");
  const env={LANG:"C",LC_ALL:"C",TEMP:root,TMP:root,TMPDIR:root};
  for(const key of ["PATH","SystemRoot","WINDIR","COMSPEC","PATHEXT","R_LIBS_USER","LOCALAPPDATA"])
    if(process.env[key])env[key]=process.env[key];
  if(!env.R_LIBS_USER && process.platform==="win32"){
    const home=[env.LOCALAPPDATA,process.env.USERPROFILE+"/AppData/Local"]
      .find(dir=>dir && existsSync(dir+"/R/win-library"));
    if(home)env.R_LIBS_USER=home+"/R/win-library/%v";
  }
  const proc=spawnSync(executable,["--vanilla","code-fixture.R"],
    {cwd:root,env,encoding:"utf8",timeout:120000,windowsHide:true});
  if(proc.error)throw proc.error;
  assert.equal(proc.status,0,"R control failed. "+proc.stderr.slice(0,500));
  const output=new Map();
  for(const line of proc.stdout.trimEnd().split(/\r?\n/)){
    const [name,rows]=line.split("\t");
    assert.ok(!output.has(name),"Duplicate R control");
    output.set(name,JSON.parse(rows));
  }
  return output;
}

// Only the test harness creates tables. The candidate runs in a read-only
// transaction over a fixed set of manufactured inputs.
const schema=`
  CREATE TEMP TABLE i25_code_policy (
    policy_name text,presence_ok boolean,records_ok boolean,people_ok boolean,
    coverage_ok boolean,joint_ok boolean,period_ok boolean,inventory_ok boolean,
    vocabulary_ok boolean,vocabulary_denominator_ok boolean,groups_ok boolean,
    record_denominator_ok boolean,person_denominator_ok boolean,min_cell integer,environment_minimum text
  );
  CREATE TEMP TABLE i25_code_selection (binding integer);
  CREATE TEMP TABLE i25_code_rules (
    binding integer,source_name text,field_name text,field_role text,system_name text,
    edition text,key_name text,person_key text,valid_from date,valid_to date,
    reference_revision text,authorized boolean,person_reviewed boolean,complete boolean,
    expected_rows integer,inventory_limit integer
  );
  CREATE TEMP TABLE i25_code_events (
    binding integer,source_name text,field_name text,record_id text,person_id text,
    event_day date,raw_token text
  );
  CREATE TEMP TABLE original AS
    SELECT b,s,f,'R-'||lpad(i::text,4,'0') AS rec,
           'P-'||lpad((CASE WHEN i<=600 THEN 1+(i-1)%100
                           WHEN i<=850 THEN i-550 ELSE i-800 END + 300*(b-1))::text,3,'0') AS pid,
           DATE '2024-06-01', CASE WHEN i<=600 THEN 'F02000' ELSE 'F03000' END AS raw
    FROM generate_series(1,1000) g(i)
    CROSS JOIN (VALUES (1,'FICT-COUNTS','analysiscode'),(2,'FICT-SECOND','analysis_code')) a(b,s,f);
`;
const fresh=`
  TRUNCATE i25_code_policy, i25_code_rules, i25_code_events, i25_code_selection;
  INSERT INTO i25_code_selection VALUES (1),(2);
  INSERT INTO i25_code_policy VALUES
    ('fictional-counts-v2',TRUE,TRUE,TRUE,TRUE,TRUE,TRUE,TRUE,TRUE,TRUE,TRUE,TRUE,TRUE,5,'5');
  INSERT INTO i25_code_rules
    SELECT DISTINCT b,s,f,'laboratory','F-LAB','E1','record_id','person_id',
           DATE '2024-01-01',DATE '2024-12-31',
           '04854fd5c41923d2d6686d0d5fc250f227b127e7b0f77be5613c2eb3f9358728',
           TRUE,TRUE,TRUE,1000,100 FROM original;
  INSERT INTO i25_code_events SELECT * FROM original;
`;
const cases={
  base:"",
  single:"DELETE FROM i25_code_selection WHERE binding=2; DELETE FROM i25_code_rules WHERE binding=2; DELETE FROM i25_code_events WHERE binding=2",
  mixed:String.raw`UPDATE i25_code_events SET raw_token=
    (ARRAY[NULL,'not-code','F02000|F03000',E' F1234\t',E'\rF01234 ','F04000','F05000'])
      [1+(right(person_id,3)::integer-1)/5] WHERE binding=1 AND right(person_id,3)::integer<=35`,
  all_missing:"UPDATE i25_code_events SET raw_token=NULL WHERE binding=1",
  record_only:"UPDATE i25_code_policy SET people_ok=FALSE",
  people_only:"UPDATE i25_code_policy SET records_ok=FALSE",
  no_coverage:"UPDATE i25_code_policy SET coverage_ok=FALSE",
  no_period:"UPDATE i25_code_policy SET period_ok=FALSE",
  no_inventory:"UPDATE i25_code_policy SET inventory_ok=FALSE",
  no_groups:"UPDATE i25_code_policy SET groups_ok=FALSE",
  no_vocabulary:"UPDATE i25_code_policy SET vocabulary_ok=FALSE",
  no_vocabulary_denominator:"UPDATE i25_code_policy SET vocabulary_denominator_ok=FALSE",
  no_record_denominator:"UPDATE i25_code_policy SET record_denominator_ok=FALSE",
  no_person_denominator:"UPDATE i25_code_policy SET person_denominator_ok=FALSE",
  inferred_vocabulary:"UPDATE i25_code_policy SET coverage_ok=FALSE,records_ok=FALSE",
  record_projection:"UPDATE i25_code_policy SET people_ok=FALSE,person_denominator_ok=FALSE",
  people_projection:"UPDATE i25_code_policy SET records_ok=FALSE,record_denominator_ok=FALSE",
  ambiguous_denominator:"UPDATE i25_code_policy SET people_ok=FALSE,person_denominator_ok=NULL",
  legacy_grant:"UPDATE i25_code_policy SET policy_name='fictional-counts-v1'",
  at_floor:"UPDATE i25_code_policy SET environment_minimum='50'",
  exact_floor:"UPDATE i25_code_policy SET environment_minimum='50.0000000000000000'",
  fractional_floor:"UPDATE i25_code_policy SET environment_minimum='50.0000000000000001'",
  long_floor:"UPDATE i25_code_policy SET environment_minimum='5.'||repeat('0',127)",
  over_floor:"UPDATE i25_code_policy SET environment_minimum='50.1'",
  bad_floor:"UPDATE i25_code_policy SET environment_minimum='0x05'",
  higher_policy:"UPDATE i25_code_policy SET min_cell=51",
  no_policy:"DELETE FROM i25_code_policy",
  no_presence:"UPDATE i25_code_policy SET presence_ok=FALSE",
  no_measure:"UPDATE i25_code_policy SET records_ok=FALSE,people_ok=FALSE",
  no_joint:"UPDATE i25_code_policy SET joint_ok=FALSE",
  wrong_policy:"UPDATE i25_code_policy SET policy_name='unknown'",
  no_grant:"UPDATE i25_code_rules SET authorized=FALSE WHERE binding=1",
  wrong_edition:"UPDATE i25_code_rules SET edition='E2' WHERE binding=1",
  wrong_role:"UPDATE i25_code_rules SET field_role='medication' WHERE binding=1",
  wrong_revision:"UPDATE i25_code_rules SET reference_revision='not-pinned' WHERE binding=1",
  wrong_key:"UPDATE i25_code_rules SET key_name='person_id' WHERE binding=1",
  unknown_code:"UPDATE i25_code_events SET raw_token='F99999' WHERE person_id BETWEEN 'P-001' AND 'P-005'",
  incomplete:"UPDATE i25_code_rules SET complete=FALSE WHERE binding=1",
  absent_binding:"DELETE FROM i25_code_rules WHERE binding=2; DELETE FROM i25_code_events WHERE binding=2",
  extra_binding:"DELETE FROM i25_code_selection WHERE binding=2",
  duplicate_selection:"INSERT INTO i25_code_selection VALUES (1)",
  unbound_event:"INSERT INTO i25_code_events (binding) VALUES (NULL)",
  shifted_date:"UPDATE i25_code_events SET event_day=DATE '2024-06-02' WHERE binding=1 AND record_id='R-0001'",
  substituted_key:"UPDATE i25_code_events SET record_id='R-9999' WHERE binding=1 AND record_id='R-0001'",
  swapped_people:"UPDATE i25_code_events SET person_id=CASE record_id WHEN 'R-0001' THEN 'P-002' ELSE 'P-001' END WHERE binding=1 AND record_id IN ('R-0001','R-0002')",
  truncated:"DELETE FROM i25_code_events WHERE binding=1 AND record_id>'R-0600'",
  recount:`DELETE FROM i25_code_events WHERE binding=1 AND record_id>'R-0600';
           UPDATE i25_code_rules SET expected_rows=600 WHERE binding=1`,
  bad_date:"UPDATE i25_code_events SET event_day=DATE '2025-01-01' WHERE binding=1 AND record_id='R-0001'",
  missing_date:"UPDATE i25_code_events SET event_day=NULL WHERE binding=1 AND record_id='R-0001'",
  wrong_source:"UPDATE i25_code_events SET source_name='FICT-SECOND' WHERE binding=1 AND record_id='R-0001'",
  duplicate_key:"UPDATE i25_code_events SET record_id='R-0002' WHERE binding=1 AND record_id='R-0001'",
  padded_key:"UPDATE i25_code_events SET record_id=' R-0001' WHERE binding=1 AND record_id='R-0001'",
  missing_key:"UPDATE i25_code_events SET record_id=NULL WHERE binding=1 AND record_id='R-0001'",
  unreviewed_person:"UPDATE i25_code_rules SET person_reviewed=FALSE WHERE binding=1",
  missing_person:"UPDATE i25_code_events SET person_id=NULL WHERE binding=1 AND record_id='R-0001'",
  invalid_person:"UPDATE i25_code_events SET person_id='' WHERE binding=1 AND record_id='R-0001'",
  overflow:"UPDATE i25_code_rules SET inventory_limit=1 WHERE binding=1",
  rare_signature:"UPDATE i25_code_events SET raw_token='F03000' WHERE binding=1 AND record_id='R-0001'",
  shared_person:"UPDATE i25_code_events SET person_id='P-001' WHERE person_id='P-301'",
  tiny_complement:"UPDATE i25_code_events SET raw_token='F03000' WHERE binding=1 AND record_id<>'R-0001'",
  wrong_field:"UPDATE i25_code_rules SET field_name='code' WHERE binding=1",
  bad_count:"UPDATE i25_code_rules SET expected_rows=999 WHERE binding=1",
  duplicate_rule:"INSERT INTO i25_code_rules SELECT * FROM i25_code_rules WHERE binding=1",
  duplicate_policy:"INSERT INTO i25_code_policy SELECT * FROM i25_code_policy",
  bad_policy_flag:"UPDATE i25_code_policy SET coverage_ok=NULL",
  wrong_validity:"UPDATE i25_code_rules SET valid_from=DATE '2024-01-02' WHERE binding=1"
};

const identity=x=>[x.source,x.field,x.section,x.item].join("|");
function index(rows){
  const indexed=new Map();
  for(const row of rows){
    assert.deepEqual(Object.keys(row),fields);
    assert.ok(!indexed.has(identity(row)),"Repeated summary");
    indexed.set(identity(row),row);
  }
  return indexed;
}
function compare(name,expected,actual){
  // Every failed linked request must have zero rows in both implementations.
  const size=expectedSizes[name]??0;
  assert.equal(expected.length,size,name+" R rows");
  assert.equal(actual.length,size,name+" SQL rows");
  const baseline=index(expected),candidate=index(actual);
  for(const [key,row] of baseline){
    assert.ok(candidate.has(key),name+" missing "+key);
    for(const field of fields)
      assert.equal(candidate.get(key)[field],row[field],name+" "+key+" "+field);
  }
}
async function run(){
  const controls=reference();
  assert.deepEqual([...controls.keys()].sort(),Object.keys(cases).sort());
  const db=new PGlite("memory://");
  let matched=0;
  try {
    await db.exec(schema);
    for(const [name,change] of Object.entries(cases)){
      await db.exec(fresh+change);
      await db.exec("BEGIN READ ONLY");
      try{
        const answer=await db.query(query);
        assert.deepEqual(answer.fields.map(f=>f.name),fields);
        compare(name,controls.get(name),answer.rows);
        matched+=answer.rows.length;
        if(name==="base"){
          const pair=answer.rows.find(r=>r.source==="FICT-COUNTS" && r.section==="combined");
          assert.equal(pair.records,1000);
          assert.equal(pair.people,300);
          // A sum of marginal person counts overcounts 50 shared contributors.
          const faulty=answer.rows.map(r=>r===pair?{...r,people:350}:r);
          assert.throws(()=>compare(name,controls.get(name),faulty),
            e=>e.code==="ERR_ASSERTION" && e.actual===350 && e.expected===300 &&
              e.message.includes("combined|FICT-PAIR people"));
        }
      } finally {await db.exec("ROLLBACK");}
    }
    console.log("PASS",controls.size,"code scenarios,",matched,"screened rows,",matched*fields.length,"fields matched R");
    console.log("PASS linked grants, exact minimum, roster, overlap, scope, distinct codes and coverage");
    console.log("PASS negative control caught summed people instead of a direct person union");
  } finally {await db.close();}
}
run().catch(e=>{console.error(e.message.slice(0,800));process.exitCode=1;});
