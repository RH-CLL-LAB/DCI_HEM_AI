import { PGlite } from "./engine.mjs";
import { readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import assert from "node:assert/strict";

const root = fileURLToPath(new URL(".", import.meta.url));
const script = fileURLToPath(new URL("runner-fixtures.R", import.meta.url));
const sql = readFileSync(new URL("baseline.sql", import.meta.url), "utf8");
const windowsR = "C:/Program Files/R/R-4.3.1/bin/Rscript.exe";
const executable = process.env.RSCRIPT || (existsSync(windowsR) ? windowsR : "Rscript");
const keys = {
  code_counts: ["scenario","item"], coverage: ["scenario","category"],
  checks: ["scenario"], scores: ["scenario","period","basis"],
  bands: ["scenario","period","basis","band"]
};
const sizes = {code_counts:9, coverage:18, checks:17, scores:50, bands:200};

function runR() {
  const env = {LANG:"C", LC_ALL:"C", TEMP:root, TMP:root, TMPDIR:root};
  for (const k of ["PATH","SystemRoot","WINDIR","COMSPEC","PATHEXT","R_LIBS_USER","LOCALAPPDATA"])
    if (process.env[k]) env[k] = process.env[k];
  if (!env.R_LIBS_USER && process.platform==="win32") {
    const homes = [env.LOCALAPPDATA,process.env.USERPROFILE && process.env.USERPROFILE+"/AppData/Local"];
    const home = homes.find(dir=>dir && existsSync(dir+"/R/win-library"));
    if (home) env.R_LIBS_USER = home+"/R/win-library/%v";
  }
  const result = spawnSync(executable, ["--vanilla",script],
    {cwd:root,encoding:"utf8",env,windowsHide:true,timeout:60000});
  if (result.error) throw result.error;
  assert.equal(result.status, 0, "R fixture harness failed. " + result.stderr.slice(0,1000));
  const sections = new Map();
  for (const line of result.stdout.trimEnd().split(/\r?\n/)) {
    if (line.startsWith("@")) {
      const section = line.slice(1);
      assert.ok(Object.hasOwn(keys,section) && !sections.has(section));
      sections.set(section,[]);
    } else {
      [...sections.values()].at(-1).push(line.split("\t"));
    }
  }
  assert.deepEqual([...sections.keys()],Object.keys(keys));
  return sections;
}

function indexed(name, rows) {
  const index = new Map();
  for (const row of rows) {
    const key = keys[name].map(k=>row[k]).join("|");
    assert.ok(!index.has(key), "Duplicate " + name + " aggregate " + key);
    index.set(key,row);
  }
  return index;
}

function compare(name, expected, actual) {
  const [header,...values] = expected;
  assert.equal(new Set(header).size,header.length);
  assert.deepEqual(header,Object.keys(actual[0]),name + " columns");
  assert.equal(values.length,sizes[name],name + " R size");
  assert.equal(actual.length,sizes[name],name + " SQL size");
  const parsed = values.map(fields=>{
    assert.equal(fields.length,header.length);
    return Object.fromEntries(header.map((k,i)=>[k,fields[i]]));
  });
  const r = indexed(name,parsed), db = indexed(name,actual);
  assert.deepEqual([...db.keys()].sort(),[...r.keys()].sort(),name + " keys");
  for (const [k,row] of db)
    for (const col of header) {
      const value = row[col];
      const reference = r.get(k)[col];
      const where = name + " " + k + " " + col;
      if (typeof value === "number") {
        assert.ok(Number.isFinite(value) && reference.trim() !== "", where);
        assert.equal(value,Number(reference),where);
      } else {
        assert.equal(value,reference === "NULL" ? null : reference,where);
      }
    }
  console.log("PASS",name,db.size,"rows",db.size*header.length,"fields");
  return db;
}

async function anchors(db, data) {
  const c=data.code_counts;
  for (const [key,records,people] of [
    ["base|F02000",600,100],["base|F03000",400,250],["base|pair",1000,300],
    ["second|pair",1000,300],["residual|pair",995,300]
  ]) {
    const x=c.get(key);
    assert.deepEqual([x.records,x.people,x.record_denominator,x.person_denominator],
      [records,people,1000,300],key);
  }
  const overlap = (await db.query(
    "SELECT count(*) AS n FROM (SELECT who FROM codes WHERE scenario='base' " +
    "GROUP BY who HAVING count(DISTINCT code)=2) overlap_people"
  )).rows[0].n;
  assert.equal(overlap,50);
  assert.equal(c.get("base|F02000").people+c.get("base|F03000").people-overlap,c.get("base|pair").people);
  const a=data.coverage.get("residual|unrecognised");
  assert.deepEqual([a.distinct_codes,a.distinct_denominator,a.well_formed_records],[1,3,996]);

  const s=data.scores;
  for (const [key,expected] of [
    ["pilot|overall|reading",[280,100,200,10,40,40,30]],
    ["pilot|overall|person_median",[100,100,200,10,10,10,0]],
    ...["2023","2024"].flatMap(yr => [
      ["pilot|"+yr+"|reading",[140,60,100,10,40,40,30]],
      ["pilot|"+yr+"|person_median",[60,60,100,10,10,40,30]]
    ]),
    ["signed|overall|reading",[2,2,0,-8.5,-7,-5.5,3]],
    ["affine|overall|reading",[1,1,1,-10,-10,-10,0]],
    ["mixed|overall|reading",[3,1,2,20,30,35,15]],
    ["fractional|overall|reading",[4,4,0,2.5,5,7.5,5]],
    ["uneven|overall|person_median",[4,4,4,5.25,11.5,17,11.75]],
    ["empty_valid|overall|person_median",[0,0,0,null,null,null,null]]
  ]) {
    const x=s.get(key);
    assert.deepEqual([x.n,x.n_people,x.n_converted,x.q1,x.median,x.q3,x.iqr],expected,key);
  }
  assert.equal(s.get("affine|overall|reading").n_sentinel,2);
  assert.equal(s.get("unsigned|overall|reading").n_invalid,1);
  const exc=s.get("exclusions|overall|reading");
  assert.deepEqual([exc.n_missing,exc.n_censored,exc.n_invalid,exc.n_sentinel],[2,2,2,2]);
  assert.deepEqual(["overall","2023","2024"].map(p=>s.get("pooled|"+p+"|person_median").median),[10,10,40]);
  assert.deepEqual(["2023","2024"].map(p=>s.get("boundary|"+p+"|reading").n),[139,141]);
  assert.deepEqual(["2023","2024"].map(p=>s.get("boundary|"+p+"|reading").n_people),[59,61]);
  for (const name of ["unknown_unit","wrong_version","outside","duplicate_event","duplicate_visit","unreviewed"]) {
    assert.equal(data.checks.get(name).status,"ineligible");
    assert.ok(![...s.values()].some(row=>row.scenario===name));
  }
  for (const row of s.values()) {
    assert.equal(row.n_total,row.n_readings+row.n_missing+row.n_censored+row.n_sentinel+row.n_invalid);
    assert.equal(row.n,row.basis==="person_median"?row.n_people:row.n_readings);
    const n=["B1","B2","B3","B4"].reduce((t,b)=>t+data.bands.get([row.scenario,row.period,row.basis,b].join("|")).n,0);
    assert.equal(n,row.n);
  }
  console.log("PASS fixed expectations, distinct overlap, local years, weighting, conversions and exclusions");
}

async function main() {
  const r = runR();
  const db = new PGlite("memory://");
  try {
    console.log("Engine",(await db.query("SELECT version() AS engine")).rows[0].engine);
    await db.exec(sql);
    const data={};
    for (const [name,statement] of Object.entries({
      code_counts:"SELECT * FROM code_counts", coverage:"SELECT * FROM coverage",
      checks:"SELECT * FROM checks", scores:"SELECT * FROM scores", bands:"SELECT * FROM bands"
    })) data[name]=compare(name,r.get(name),(await db.query(statement)).rows);
    await anchors(db,data);
    // Negative control. Emulate omission of the +1 affine offset in one
    // synthetic aggregate. Require the exact intended field to fail comparison.
    await db.exec("BEGIN");
    try {
      await db.exec("UPDATE observations SET x=x-1 WHERE scenario='affine' AND period='overall' AND basis='reading'");
      const faulty=(await db.query("SELECT * FROM scores")).rows;
      assert.throws(()=>compare("scores",r.get("scores"),faulty),
        err=>err.code==="ERR_ASSERTION" && err.message.includes("affine|overall|reading q1") &&
             err.actual===-11 && err.expected===-10);
    } finally { await db.exec("ROLLBACK"); }
    console.log("PASS negative control caught an omitted affine offset");
    console.log("PASS actual R and synthetic in-memory PostgreSQL comparisons");
  } finally { await db.close(); }
}

main().catch(error=>{ console.error(error.message.slice(0,1500)); process.exitCode=1; });
