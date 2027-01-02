// node validate-reference.mjs. Public definitions and fictional probes only.
// The already installed embedded PostgreSQL engine reads a verified in-memory
// Blob. No service, external CSV module, observations or review files are used.
import {PGlite} from "./engine.mjs";
import {createHash} from "node:crypto";
import {spawnSync} from "node:child_process";
import {existsSync, readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";

const root=fileURLToPath(new URL(".",import.meta.url));
const file=name=>readFileSync(new URL("../runner-r1/config/i25-project/"+name,import.meta.url));
const sql=readFileSync(new URL("reference-query.sql",import.meta.url),"utf8");
const manifestPin="55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae";
const dataPin="069f80721588a79ccf25e32f2207527de85687f39fd30be4fd273aa8345d4703";
const decisionPin="929c54222800d996856135c87360a6b5a68c8d7781b570c37c312591063b7d1e";
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const fields=["probe","system","edition","code","state","reason","source_row","start","end",
              "label","full","axis","unit","context","warning","observation","local_mapping","notice"];
const hidden=["reason","source_row","start","end","label","full","axis","unit","context","warning","notice"];
const sizes={npu:25812,npu_dated:25812,first:20547,last:20547,missing_day:18651,
             gap_first:18,gap_last:18,exact:21,invalid:6};

function verifiedBytes(){
  const raw=file("manifest.json"), data=file("definitions.csv");
  assert.equal(sha(raw),manifestPin);
  const meta=JSON.parse(raw);
  assert.equal(meta.schema,"i25.exact-reference.3");
  assert.equal(meta.rows,46359);
  assert.equal(meta.held,0);
  assert.equal(meta.observations,"not_collected");
  assert.equal(meta.local_mapping,"unapproved");
  assert.equal(meta.csv_sha256,dataPin);
  assert.equal(meta.decision_sha256,decisionPin);
  assert.equal(sha(data),dataPin);
  assert.equal(sha(file("decision.json")),decisionPin);
  return data;
}

function reference(){
  const local="C:/Program Files/R/R-4.3.1/bin/Rscript.exe";
  const executable=process.env.RSCRIPT || (existsSync(local)?local:"Rscript");
  const env={LANG:"en_US.UTF-8",LC_ALL:process.platform==="win32"?"English_United States.utf8":"C.UTF-8",
             TEMP:root,TMP:root,TMPDIR:root};
  for(const key of ["PATH","SystemRoot","WINDIR","COMSPEC","PATHEXT","R_LIBS_USER","LOCALAPPDATA"])
    if(process.env[key])env[key]=process.env[key];
  if(!env.R_LIBS_USER && process.platform==="win32"){
    const home=env.LOCALAPPDATA || process.env.USERPROFILE+"/AppData/Local";
    if(existsSync(home+"/R/win-library"))env.R_LIBS_USER=home+"/R/win-library/%v";
  }
  const proc=spawnSync(executable,["--vanilla","reference-cases.R"],
    {cwd:root,env,encoding:"utf8",timeout:240000,windowsHide:true});
  if(proc.error)throw proc.error;
  assert.equal(proc.status,0,"R check failed. "+proc.stderr.slice(0,400));
  const controls=new Map();
  for(const line of proc.stdout.trimEnd().split(/\r?\n/)){
    const [name,n,digest]=line.split("\t");
    assert.ok(Object.hasOwn(sizes,name) && !controls.has(name),"Unexpected R control");
    assert.equal(Number(n),sizes[name]);
    if(name==="invalid")assert.equal(digest,"rejected");
    else assert.match(digest,/^[0-9a-f]{64}$/);
    controls.set(name,digest);
  }
  assert.equal(controls.size,Object.keys(sizes).length);
  return controls;
}

const setup=`
  CREATE TEMP TABLE imported(
    sys text,edition text,source_row integer,code text,from_text text,to_text text,
    label text,full_label text,axis text,unit text,context text,disposition text,reason text,notice text);
  CREATE TEMP TABLE i25_reference_receipt(manifest_sha text,definitions_sha text,decision_sha text);
  CREATE TEMP TABLE i25_reference_probes(probe integer PRIMARY KEY, system text COLLATE "C",
    edition text COLLATE "C",code text COLLATE "C",day date);
  CREATE TEMP TABLE i25_reference_rows(
    system text COLLATE "C",edition text COLLATE "C",source_row integer,code text COLLATE "C" NOT NULL,
    valid_from date,valid_to date,label text NOT NULL,full_label text NOT NULL,axis text NOT NULL,
    unit text NOT NULL,context text NOT NULL,notice text NOT NULL,
    PRIMARY KEY(system,edition,source_row),
    CHECK ((system='DK-PATO' AND edition='patoSnoMed-2027-01'
            AND valid_from IS NOT NULL AND valid_to IS NOT NULL AND valid_from<=valid_to)
        OR (system='IFCC-NPU' AND edition='ifcc-retrieved-2027-01-02' AND valid_to IS NULL)),
    CHECK (code<>'' AND label<>''),
    CHECK (full_label<>'' OR (system='DK-PATO' AND source_row=797 AND code='FE14K0' AND notice<>'')));
`;
async function load(db,data){
  await db.exec(setup);
  await db.exec("COPY pg_temp.imported FROM '/dev/blob' WITH (FORMAT CSV,HEADER true,ENCODING 'UTF8')",
                {blob:new Blob([data])});
  await db.exec(`
    INSERT INTO i25_reference_rows
      SELECT sys,edition,source_row,code,nullif(from_text,'')::date,nullif(to_text,'')::date,
             label,full_label,axis,unit,context,notice
      FROM imported WHERE disposition='display' AND reason='';
    CREATE INDEX ON i25_reference_rows(system,edition,code);
    ANALYZE i25_reference_rows;
  `);
  const {rows}=await db.query(`
    WITH ordered AS (
      SELECT *,lag(valid_to) OVER same_key AS prev_end,
             row_number() OVER same_key AS ix FROM i25_reference_rows
      WINDOW same_key AS (PARTITION BY system,edition,code ORDER BY valid_from)
    )
    SELECT count(*) AS n,count(*) FILTER (WHERE ix>1 AND
      (system='IFCC-NPU' OR prev_end>=valid_from)) AS overlapping
    FROM ordered`);
  assert.deepEqual(rows,[{n:46359,overlapping:0}]);
  await db.query("INSERT INTO i25_reference_receipt VALUES ($1,$2,$3)",[manifestPin,dataPin,decisionPin]);
}

const pathology=`FROM i25_reference_rows WHERE system='DK-PATO'`;
const lab=`FROM i25_reference_rows WHERE system='IFCC-NPU'`;
const gaps=`FROM (SELECT *,lead(valid_from) OVER (PARTITION BY code ORDER BY valid_from) AS upcoming `+
  pathology+`) s WHERE valid_to+1<upcoming`;
const scenarios={
  npu:"SELECT source_row,system,edition,code,NULL::date "+lab,
  npu_dated:"SELECT source_row,system,edition,code,DATE '2024-01-01' "+lab,
  first:"SELECT source_row,system,edition,code,valid_from "+pathology,
  last:"SELECT source_row,system,edition,code,valid_to "+pathology,
  missing_day:"SELECT min(source_row),system,edition,code,NULL::date "+pathology+" GROUP BY system,edition,code",
  gap_first:"SELECT source_row,system,edition,code,valid_to+1 "+gaps,
  gap_last:"SELECT source_row,system,edition,code,upcoming-1 "+gaps,
  exact:`
    SELECT i,'IFCC-NPU','ifcc-retrieved-2027-01-02',identifier,NULL::date
    FROM unnest(ARRAY['NPU3300','NPU03300','NPU6031','NPU06031','NPU3856','NPU03856',
                       'NPU63013','npu03899','NPU03899 ',' NPU03899','FE14K0','NPU000000'])
      WITH ORDINALITY t(identifier,i)
    UNION ALL
    SELECT i+12,'DK-PATO','patoSnoMed-2027-01',identifier,
           CASE i WHEN 7 THEN DATE '1939-12-31' WHEN 8 THEN DATE '2500-01-02'
                  WHEN 9 THEN DATE '1980-12-18' ELSE DATE '2027-01-01' END
    FROM unnest(ARRAY['FE14K0','FE13M0','NPU03899','fe14k0','FE14K0 ',' FE13M0','F01051','F01051','M48820'])
      WITH ORDINALITY t(identifier,i)`,
  invalid:`VALUES
    (1,'IFCC-NPU','wrong','NPU03899',NULL::date),
    (2,'DK-PATO','wrong','FE14K0',DATE '2027-01-01'),
    (3,'SNOMED-CT','patoSnoMed-2027-01','FE14K0',DATE '2027-01-01'),
    (4,'SDS','patoSnoMed-2027-01','FE13M0',DATE '2027-01-01'),
    (5,'IFCC-NPU','ifcc-retrieved-2027-01-02','',NULL::date)`
};

function compare(name,answer,controls){
  const rows=answer.rows;
  assert.deepEqual(answer.fields.map(f=>f.name),fields);
  assert.equal(rows.length,sizes[name]-(name==="invalid"?1:0),name);
  let prev=0;
  const digest=createHash("sha256");
  for(const row of rows){
    assert.ok(row.probe>prev);
    assert.equal(row.observation,"not_collected");
    assert.equal(row.local_mapping,"unapproved");
    if(row.state!=="defined")for(const key of hidden)assert.equal(row[key],"");
    if(name==="invalid")assert.equal(row.state,"invalid_request");
    for(const key of fields)assert.ok(row[key]!==null && !/[\t\n\r]/.test(row[key]));
    digest.update((prev===0?"":"\n")+fields.map(key=>row[key]).join("\t"),"utf8");
    prev=row.probe;
  }
  if(name!=="invalid")assert.equal(digest.digest("hex"),controls.get(name),name+" R/SQL parity");
  if(name==="exact"){
    assert.equal(new Set(rows.slice(0,6).map(r=>r.source_row)).size,6);
    assert.equal(rows[6].state,"retired_in_labterm");
    assert.equal(rows[12].label,"CSF1R mutation ikke påvist");
    assert.equal(rows[12].full,"");
    assert.match(rows[12].notice,/project-confirmed/i);
    assert.equal(rows[12].warning,"project_confirmed_short_text");
    assert.equal(rows[13].label,"CEBPA mutation ikke påvist");
    assert.equal(rows[13].full,rows[13].label);
    // Negative control. A single incorrect text must fail the full-row comparison.
    const faulty=rows.map((r,i)=>i===12?{...r,label:rows[13].label}:r);
    const bad=sha(faulty.map(r=>fields.map(k=>r[k]).join("\t")).join("\n"));
    assert.notEqual(bad,controls.get(name));
  }
}

async function run(){
  const data=verifiedBytes();
  const controls=reference();
  const db=new PGlite("memory://");
  try{
    await load(db,data);
    for(const [name,source] of Object.entries(scenarios)){
      await db.exec("TRUNCATE i25_reference_probes; INSERT INTO i25_reference_probes "+source+
                    "; ANALYZE i25_reference_probes");
      await db.exec("BEGIN READ ONLY");
      try { compare(name,await db.query(sql),controls); }
      finally {await db.exec("ROLLBACK");}
      if(name==="invalid"){
        await assert.rejects(db.exec(`INSERT INTO i25_reference_probes VALUES
          (6,'DK-PATO','patoSnoMed-2027-01','FE14K0',DATE '2026-02-29')`),e=>e.code==="22008");
      }
      console.log("PASS",name,sizes[name]);
    }
    await db.exec("TRUNCATE i25_reference_probes; INSERT INTO i25_reference_probes "+scenarios.exact);
    for(const column of ["manifest_sha","definitions_sha","decision_sha"]){
      await db.exec("BEGIN; UPDATE i25_reference_receipt SET "+column+"='stale'");
      try {assert.equal((await db.query(sql)).rows.length,0);}
      finally {await db.exec("ROLLBACK");}
    }
    assert.ok(verifiedBytes().equals(data));
    console.log("PASS",Object.values(sizes).reduce((a,b)=>a+b),"public probes, full R parity, refused invalid inputs");
    console.log("PASS 46,359 release 3 rows, both interval endpoints, 18 gaps and three stale-receipt refusals");
  } finally {await db.close();}
}
run().catch(e=>{console.error(e.message.slice(0,600));process.exitCode=1;});
