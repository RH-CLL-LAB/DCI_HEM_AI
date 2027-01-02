"""Recheck immutable local evidence and run the offline SQL controls. No connection parameters."""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import zipfile

from compile_reference import WORK, RUN, read_json, immutable, need, sha
from quality_project import PIN, verified_samples
from check_integrated import verify

ROOT = WORK.parent
SQL = ROOT / "sql-validation"
LOCAL = ROOT / "local-validation"
QUALITY = "75d89d3c944313413bb9c140c0d3d2cae3d38b4e51de0ac53e4627e318bb7f69"
PROBES = {
    "validate.mjs": "PASS actual R and synthetic in-memory PostgreSQL comparisons",
    "validate-codes.mjs": "PASS 44 code scenarios, 348 screened rows, 4872 fields matched R",
    "validate-measurement.mjs": "PASS rank SQL versus R, 49 streams, 359 rows, 7 extra authorization or completeness gates",
    "validate-reference.mjs": "PASS 111432 public probes, full R parity, refused invalid inputs",
}


def checked(cmd, directory, marker, env):
    run = subprocess.run(cmd, cwd=directory, env=env, check=False, timeout=360,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lines = run.stdout.decode("utf-8", "replace").splitlines()
    need(run.returncode == 0 and marker in lines, "Failed local check " + Path(cmd[-1]).name)
    print(marker, flush=True)
    return [s for s in lines if s.startswith("PASS ")]


def sources():
    files = [RUN / "RUN_I25_READINESS.R", RUN / "RUN_DALYCARE_ATLAS_73_SOURCE.R",
             RUN / "R/run_atlas.R", RUN / "R/publication.R", RUN / "R/metadata_export.R",
             RUN / "tests/generate-production-site.R", SQL / "package-lock.json",
             WORK / "check_integrated.py", WORK / "quality_project.py", Path(__file__).resolve()]
    for base, pattern in [(RUN/"R","i25*.R"), (RUN/"scripts","*i25*.R"),
                          (SQL,"*.mjs"), (SQL,"*.sql"), (SQL,"*.R")]:
        files.extend(base.glob(pattern))
    return {f.relative_to(ROOT).as_posix(): sha(f) for f in sorted(files)}


def guard():
    need(len(verified_samples(QUALITY)) == 5, "Quality record changed")
    need(not any(p.name.lower()=="next-build.json" for p in (WORK/"review").rglob("*")),
         "Reconcile review feedback before repeating the checks")


def review_site(n):
    folder = ROOT / f"integrated-{n}-project"
    scope = LOCAL / f"screen-{n}"
    record = read_json(scope/"scope.json")
    site = verify(n, project=True)
    need(site == read_json(folder/"verification.json") and site["unchanged_tables"] == 155 and
         site["pack"] == PIN and record["build_id"] == site["build_id"] and
         record["catalog_sha256"] == sha(folder/"site/metadata/catalog.json") and
         record["inventory_sha256"] == sha(scope/"field-inventory.csv") and
         record["field_screen_sha256"] == sha(scope/"field-screen.csv") and
         record["synthetic_only"] is True and record["sources"] == n and
         record["collection_authorized"] is False and record["field_bindings_granted"] == 0,
         "Stale field or site record")
    catalog = read_json(folder/"site/metadata/catalog.json")
    fields = catalog["dictionary"]["fields"]
    expected = {(f["table_name"],f["column_name"]):f for f in fields}
    rows = list(csv.DictReader(io.StringIO((scope/"field-screen.csv").read_text(encoding="utf-8-sig")),strict=True))
    need(len(rows) == len(fields) == len(expected) == record["fields"] and
         Counter(r["kind"] for r in rows) == record["screening"], "Incorrect coverage")
    for row in rows:
        f = expected.pop((row["source"],row["field"]))
        limited = f["protection"]!="schema_only" or f["source_listed"] is not True
        need(row["collection_authorised"]=="FALSE" and row["observation"]=="not_collected" and
             (row["kind"]=="identity_only")==limited and
             (not limited or row["type_hint"]==row["role"]==""), "Invalid field authority")
    need(not expected, "Field dropped")
    print("PASS",n,"sources,",len(rows),"fields, no new authority and 155 identical tables",flush=True)
    return dict(site=site,field_screen=sha(scope/"scope.json"),fields=len(rows),classes=record["screening"])


def archive(path,n):
    with zipfile.ZipFile(path) as z:
        manifest = json.loads(z.read("public-manifest.json"))
        members = {e["path"]:e for e in manifest["files"]}
        need(len(members)==len(manifest["files"])==len(z.namelist())-1 and
             set(z.namelist())==set(members)|{"public-manifest.json"}, "Archive inventory mismatch")
        for key, entry in members.items():
            body = z.read(key)
            need(entry["bytes"]==len(body) and entry["sha256"]==hashlib.sha256(body).hexdigest(),
                 "Archive digest mismatch")
            need(not key.startswith(("/", "reviewer/")) and "\\" not in key and
                 all(p not in ("",".","..") for p in key.split("/")) and
                 not any(word in key.lower() for word in ("answer-key","review-items","questions.json","decisions.csv")),
                 "Non-reader material in archive")
        c = json.loads(z.read("metadata/catalog.json"))
        need(c["synthetic_validation"] is True and c["runner_release"]=="I25" and
             len(c["dictionary"]["sources"])==n and c["build_id"]==manifest["build_id"] and
             c["evidence"]["person_medians"]=="not_collected" and c["governance"]["training_allowed"] is False,
             "Unexpected synthetic archive scope")
        tables={e["id"]:e["sha256"] for e in c["tables"]}
        for t in c["tables"]:
            need(members[t["csv"]]["sha256"]==t["sha256"],"Stale catalogued table")
        need(len(tables)==len(c["tables"]),"Duplicate table")
        return c,tables,dict(build_id=c["build_id"],files=len(z.namelist()),zip_sha256=sha(path))


def fresh(n):
    root=RUN/".artifact-temp"/f"readiness-{n}"
    builds=list((root/"runs").glob("*/site.zip"))
    need(len(builds)==1,"Expected a single new, verified rehearsal")
    a,before,first=archive(root/"collected-site.zip",n)
    b,after,second=archive(builds[0],n)
    need(a["build_origin"]=="collection" and b["build_origin"]=="offline_rebuild" and
         a["run_id"]==b["run_id"] and a["build_id"]!=b["build_id"] and
         b["parent_build_id"]==a["build_id"] and before.keys()==after.keys() and
         before["column_profiles"]==after["column_profiles"],"Unverified rebuild lineage")
    changed=sorted(k for k in before if before[k]!=after[k])
    print("PASS",n,"fresh build, archive and parent checks,",len(changed),"changed tables")
    return dict(collection=first,rebuild=second,tables=len(before),changed_tables=changed)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--rscript",default="Rscript")
    ap.add_argument("--archives",action="store_true",help="Verify the two fresh fixture runs separately")
    args=ap.parse_args()
    guard()
    state=sources()
    result=dict(scope="synthetic_local_only",ngc_status="HOLD",live=False,
                collection_authorised=False,transfer_authorised=False,pack=PIN,review=QUALITY)
    if args.archives:
        result["fresh"]=[fresh(n) for n in (6,73)]
        name="rehearsal-archives.json"
    else:
        result["integrated"]=[review_site(n) for n in (6,73)]
        env={k:os.environ[k] for k in ("PATH","SystemRoot","WINDIR","COMSPEC","PATHEXT","R_LIBS_USER",
                                       "LOCALAPPDATA","LANG","LC_ALL","TEMP","TMP","TMPDIR") if k in os.environ}
        env["RSCRIPT"]=args.rscript
        checked([args.rscript,"--vanilla","RUN_I25_READINESS.R"],RUN,
                "I25 local checks passed. NGC remains on HOLD.",env)
        result["probes"]={k:checked(["node",k],SQL,v,env) for k,v in PROBES.items()}
        result["checked_source_files"]=state
        name="rehearsal-core.json"
    guard()
    need(state==sources(),"Sources changed during validation")
    immutable(LOCAL/name,json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True).encode("utf-8"))
    print("PASS",name,sha(LOCAL/name),"NGC remains on hold")
