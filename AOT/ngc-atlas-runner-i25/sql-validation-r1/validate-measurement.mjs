// Local synthetic test only. No path, DSN, query fragment or input from the command line.
import {PGlite} from "./engine.mjs";
import {existsSync, readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {spawnSync} from "node:child_process";
import assert from "node:assert/strict";

const root=fileURLToPath(new URL(".",import.meta.url));
const read=name=>readFileSync(new URL(name,import.meta.url),"utf8");
const fields=("id status period basis band n n_total n_readings n_people n_missing n_censored "+
  "n_sentinel n_invalid n_converted q1 median q3 iqr band_n band_people").split(" ");
const key=r=>[r.id,r.period,r.basis,r.band].join("|");
const numberFields=new Set(fields.slice(5));
const distribution=new Set(["q1","median","q3","iqr"]);
const sqlOnly=["bad_policy","no_authority","missing_policy","duplicate_policy","incomplete",
  "truncated","extra_events"];

function rControl() {
  const windows="C:/Program Files/R/R-4.3.1/bin/Rscript.exe";
  const env={TEMP:root,TMP:root,TMPDIR:root,LANG:"C",LC_ALL:"C"};
  for(const name of ["PATH","SystemRoot","WINDIR","COMSPEC","PATHEXT","R_LIBS_USER","LOCALAPPDATA"])
    if(process.env[name]) env[name]=process.env[name];
  if(!env.R_LIBS_USER&&process.platform==="win32"&&env.LOCALAPPDATA)
    env.R_LIBS_USER=env.LOCALAPPDATA+"/R/win-library/%v";
  const result=spawnSync(existsSync(windows)?windows:"Rscript",["--vanilla","measurement-cases.R"],
    {cwd:root,env,encoding:"utf8",windowsHide:true,timeout:120000});
  if(result.error) throw result.error;
  assert.equal(result.status,0,"R aggregate comparison failed. "+result.stderr.slice(0,400));
  const [header,...lines]=result.stdout.trimEnd().split(/\r?\n/);
  assert.deepEqual(header.split("\t"),fields);
  return lines.map(line=>{
    const tokens=line.split("\t");
    assert.equal(tokens.length,fields.length);
    return Object.fromEntries(fields.map((f,i)=>{
      const v=tokens[i];
      assert.notEqual(v.trim(),"");
      return [f,v==="NULL"?null:numberFields.has(f)?Number(v):v];
    }));
  });
}
function keyed(rows) {
  const data=new Map();
  for(const row of rows) {
    assert.deepEqual(Object.keys(row),fields);
    assert(!data.has(key(row)),"Repeated summary "+key(row));
    data.set(key(row),row);
  }
  return data;
}
function compare(actual,expected,description) {
  const got=keyed(actual), want=keyed(expected);
  assert.deepEqual([...got.keys()].sort(),[...want.keys()].sort(),description+" key set");
  for(const [k,row] of got) for(const f of fields) {
    const a=row[f],b=want.get(k)[f];
    if(distribution.has(f)&&a!==null&&b!==null) {
      assert(typeof a==="number"&&typeof b==="number"&&Number.isFinite(a)&&Number.isFinite(b)
        &&Math.abs(a-b)<=1e-12*Math.max(1,Math.abs(a),Math.abs(b)),description+" "+k+" "+f);
    } else assert.equal(a,b,description+" "+k+" "+f);
  }
}
function blocked(rows,id) {
  const hits=rows.filter(r=>r.id===id);
  assert.equal(hits.length,1,id+" single status");
  assert.equal(hits[0].status,"ineligible");
  assert(fields.slice(2).every(f=>hits[0][f]===null),id+" exposed a blocked aggregate");
}
async function run() {
  const control=rControl();
  assert.equal(control.length,363);
  assert.equal(new Set(control.map(r=>r.id)).size,53);
  const statement=read("measurement-query.sql");
  const db=new PGlite("memory://");
  try {
    await db.exec(read("baseline.sql"));
    await db.exec(read("measurement-cases.sql"));
    // Both truncated and full renamed snapshots must lose eligibility.
    for (const [source,alias] of [["missing_year","renamed_snapshot"],["pilot","unlisted_snapshot"]]) {
      for (const table of ["i25_events","i25_units","i25_policy"]) {
        await db.exec("INSERT INTO pg_temp."+table+" SELECT (jsonb_populate_record(NULL::pg_temp."+table+
          ", to_jsonb(t)||jsonb_build_object('id','"+alias+"'))).* FROM pg_temp."+table+" t WHERE id='"+source+"'");
      }
    }
    await db.exec("SET TIME ZONE 'America/New_York'; SET extra_float_digits=1; BEGIN READ ONLY");
    try {
      assert.equal((await db.query("SHOW transaction_read_only")).rows[0].transaction_read_only,"on");
      const ids=[...new Set(control.map(r=>r.id)),...sqlOnly];
      const query=async (chosen,sql=statement)=>(await db.query(sql,[chosen])).rows;
      for(const id of ["renamed_snapshot","unlisted_snapshot"]) blocked(await query([id]),id);
      console.log("PASS missing-year and full-snapshot aliases refused");
      const all=await query(ids);
      assert.equal(all.length,370);
      const data=keyed(all);
      const rejected=all.filter(r=>r.status==="ineligible");
      const visible=all.filter(r=>r.status==="complete");
      assert.equal(rejected.length,42);
      for(const id of ["missing_year","changed_id","shifted_period","changed_owner"]) blocked(all,id);
      assert.equal(visible.length,328);
      for(const row of rejected) blocked(all,row.id);
      for(const id of sqlOnly) blocked(all,id);
      compare(all.filter(r=>!sqlOnly.includes(r.id)),control,"R");
      console.log("PASS rank SQL versus R, 53 cases, 363 rows, 7 extra authorization or completeness gates");
      const direct=(await db.query(
        "SELECT c.scenario AS id,c.status,period,basis,band,s.n,n_total,n_readings,s.n_people,"+
        "n_missing,n_censored,n_sentinel,n_invalid,n_converted,q1,median,q3,iqr,b.n AS band_n,"+
        "b.n_people AS band_people FROM pg_temp.checks c LEFT JOIN pg_temp.scores s USING(scenario) "+
        "LEFT JOIN pg_temp.bands b USING(scenario,period,basis)")).rows;
      const original=new Set(direct.map(r=>r.id));
      assert.equal(original.size,17);
      assert.equal(direct.length,206);
      compare(all.filter(r=>original.has(r.id)),direct,"PostgreSQL percentiles");
      console.log("PASS independent continuous percentiles, 17 baseline streams and 206 rows");
      for(const row of visible) {
        assert.equal(row.n,row.basis==="reading"?row.n_readings:row.n_people);
        assert.equal(row.n_total,row.n_readings+row.n_missing+row.n_sentinel+row.n_invalid+row.n_censored);
        const bands=["B1","B2","B3","B4"].map(b=>data.get(key({...row,band:b})));
        assert.equal(bands.reduce((n,r)=>n+r.band_n,0),row.n);
        assert(row.band_people<=Math.min(row.n_people,row.band_n));
        if(row.n===0) assert([...distribution].every(f=>row[f]===null));
        else assert(row.q1<=row.median&&row.median<=row.q3&&row.iqr>=0);
      }
      const at=(id,p="overall",b="reading")=>data.get([id,p,b,"B1"].join("|"));
      assert.deepEqual([at("pilot").median,at("pilot","overall","person_median").median],[40,10]);
      assert.deepEqual(["overall","2023","2024"].map(p=>at("two_years",p,"person_median").median),[25,15,40]);
      assert.deepEqual([at("signed_delta").n,at("unsigned_delta").n,at("numeric_limits").n_invalid],[4,2,7]);
      assert.deepEqual(["2023","2024"].map(p=>at("valid_dates",p).n),[1,1]);
      for(const rows of [data,keyed(control)]) {
        for(const p of ["overall","2023"]) {
          const median=rows.get(["median_edge",p,"person_median","B3"].join("|"));
          assert.deepEqual([median.median,median.band_n,median.band_people],[20,1,1]);
          const width=rows.get(["sentinel_width",p,"reading","B1"].join("|"));
          assert.deepEqual([width.n_sentinel,width.n_invalid,width.n_readings],[1,2,0]);
        }
      }
      console.log("PASS exact binary64 median at band boundary and trimmed sentinel byte limit");
      assert.deepEqual(await query([]),[]);
      blocked(await query(["pilot","pilot"]),"pilot");
      const subset=await query(["pilot","missing_fixture"]);
      blocked(subset,"missing_fixture");
      compare(subset.filter(r=>r.id==="pilot"),all.filter(r=>r.id==="pilot"),"Selected subset");
      console.log("PASS annual and pooled medians, unit rules, malformed tokens, policy, context, time zone and selection gates");
      const lowerOnly=statement.replace("(n+2)/2","(n+1)/2");
      assert.notEqual(lowerOnly,statement);
      const wrong=await query(["two_years"],lowerOnly);
      const broken=wrong.find(r=>r.period==="overall"&&r.basis==="person_median");
      assert.equal(broken.median,20);
      assert.throws(()=>compare(wrong,control.filter(r=>r.id==="two_years"),"mutant"),
        e=>e.code==="ERR_ASSERTION"&&e.message.includes("mutant two_years|"));
      console.log("PASS negative control caught lower-middle selection instead of an even-sample median");
    } finally {await db.exec("ROLLBACK");}
    console.log("PASS in-memory, read-only aggregate query, 18 numerical cases and 42 blocked");
  } finally {await db.close();}
}
run().catch(e=>{console.error(e.message.slice(0,600));process.exitCode=1;});
