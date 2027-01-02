"""Build a narrow local validation archive, verify an isolated extraction and run R checks."""
import argparse
import hashlib
import io
import json
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path
from compile_reference import OUT, WORK, RUN, immutable, need, read_json, sha
from quality_round import PACK, ROUND, PINS

FILES = """RUN_I25_REFERENCE.R
R/i25_terminology.R
R/i25_reference_pack.R
R/i25_rf2.R
docs/I25-reference.md
docs/I25-rf2.md
tests/test-i25-reference.R
tests/test-i25-rf2.R
config/i25-reference/definitions.csv
config/i25-reference/manifest.json""".splitlines()
KIT = WORK.parent/"local-validation"
NAME = "I25-reference-local-only.zip"


def check_status():
    need(sha(OUT/"manifest.json")==PACK,"Unverified reference release")
    manifest = read_json(OUT/"manifest.json")
    need(sha(OUT/"definitions.csv")==manifest["csv_sha256"],"Changed definitions")
    need(sha(WORK/"review/receipt.json")==manifest["review_sha256"],"Unverified review receipt")
    for rel, digest in read_json(WORK/"review/receipt.json").items():
        need(sha(WORK/rel)==digest,"Changed review evidence")
    for path, digest in PINS.items():
        need(sha(WORK/path)==digest,"Changed triage")
    need(sha(ROUND/"receipt.json")=="8fc984a4431c8abafbec639fc9d8d4390a006dad48ec39718fb6f9909872a5ee","Unverified quality round")
    receipt=read_json(ROUND/"receipt.json")
    need(sha(ROUND/"review-items.csv")==receipt["review_sha256"] and
         sha(WORK/"review/pending.csv")==receipt["pending_sha256"],"Changed sampling evidence")
    # Stop and require a new release after any human response. Do not silently ignore feedback.
    need(not any((WORK/"review").rglob("next-build.json")),"Review feedback requires a new release decision")


def create(resolved=False,project=False):
    resolved=resolved or project
    check_status()
    files=list(FILES)
    pin=PACK
    if resolved:
        from resolve_release import R2,verify_files
        from quality_resolved import PIN,CURRENT
        verify_files()
        need(sha(R2/"manifest.json")==PIN and
             sha(R2/"definitions.csv")==read_json(R2/"manifest.json")["csv_sha256"],
             "Unverified second edition")
        need(sha(CURRENT/"receipt.json")=="4ba7a3e1f93699b011bfb439cec6f09c5a383fef125f4055fa5c7cd10a6bf097"
             and sha(CURRENT/"review-items.csv")==read_json(CURRENT/"receipt.json")["review_sha256"],
             "Stale second review round")
        files.extend(["RUN_I25_RESOLVED.R","R/i25_resolved.R","docs/I25-resolved.md",
                      "tests/test-i25-resolved.R","config/i25-resolved/manifest.json",
                      "config/i25-resolved/definitions.csv"])
        pin=PIN
    if project:
        from quality_project import verified_samples
        samples=verified_samples("75d89d3c944313413bb9c140c0d3d2cae3d38b4e51de0ac53e4627e318bb7f69")
        need(len(samples)==5,"Incomplete project quality record")
        project_dir=RUN/"config/i25-project"
        pin="55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae"
        need(sha(project_dir/"manifest.json")==pin,"Unverified project pack")
        meta=read_json(project_dir/"manifest.json")
        need(meta["previous"]==PIN and meta["held"]==0 and meta["external_conflicts"]==1 and
             sha(project_dir/"decision.json")==meta["decision_sha256"] and
             sha(project_dir/"definitions.csv")==meta["csv_sha256"],"Changed project evidence")
        files.extend(["RUN_I25_PROJECT.R","R/i25_project.R","tests/test-i25-project.R",
                      "docs/I25-project.md","config/i25-project/definitions.csv",
                      "config/i25-project/manifest.json","config/i25-project/decision.json"])
    payload={}
    for rel in files:
        path=RUN/rel
        need(path.resolve().is_relative_to(RUN.resolve()) and not path.is_symlink(),"Unsafe kit path")
        payload[rel]=path.read_bytes()
        # Reproduce the historical reference-only kit after the working runner's
        # field discovery changed. The new readiness kit uses the current module.
        if rel=="R/i25_terminology.R" and sha(path)!="0368cadb43a1d1a7c1d292982794b0734b931cb87519e4ec9c76096ad178cea9":
            frozen=KIT/"I25-project-local-only.zip"
            need(sha(frozen)=="2a94172ae36b8a72ef32b26a1d6f3a72127e6a7687555d053dd18d8acba42421",
                 "Missing historical source for the archived kit")
            with zipfile.ZipFile(frozen) as archive:
                payload[rel]=archive.read(rel)
            need(hashlib.sha256(payload[rel]).hexdigest()=="0368cadb43a1d1a7c1d292982794b0734b931cb87519e4ec9c76096ad178cea9",
                 "Unexpected historical helper")
    checksums={k:hashlib.sha256(v).hexdigest() for k,v in payload.items()}
    manifest={"scope":"offline-reference-test-only","live":False,"transfer":False,
              "clinical_approval":False,"pack":pin,"files":checksums}
    payload["local-check.json"]=json.dumps(manifest,indent=2,sort_keys=True).encode()
    data=io.BytesIO()
    with zipfile.ZipFile(data,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,body in sorted(payload.items()):
            entry=zipfile.ZipInfo(name,date_time=(2027,1,2,0,0,0))
            entry.create_system=3
            entry.external_attr=0o100644<<16
            z.writestr(entry,body,compress_type=zipfile.ZIP_DEFLATED)
    return data.getvalue(),payload


def run(rscript,resolved=False,project=False):
    resolved=resolved or project
    data,payload=create(resolved,project)
    archive_path=KIT/("I25-project-local-only.zip" if project else "I25-resolved-local-only.zip" if resolved else NAME)
    with tempfile.TemporaryDirectory(prefix="i25-local-",dir=KIT if project else None) as tmp:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            need(z.namelist()==sorted(payload) and z.testzip() is None,"Invalid archive")
            for name in sorted(payload):
                raw=z.read(name)
                need(raw==payload[name],"Changed archive member")
                immutable(Path(tmp)/name,raw)
        scripts=["RUN_I25_REFERENCE.R","tests/test-i25-reference.R","tests/test-i25-rf2.R"]
        if resolved:
            scripts+=["RUN_I25_RESOLVED.R","tests/test-i25-resolved.R"]
        if project:
            scripts+=["RUN_I25_PROJECT.R","tests/test-i25-project.R"]
        for file in scripts:
            subprocess.run([rscript,"--vanilla",file],cwd=tmp,check=True,timeout=240)
    check_status()
    need(data==create(resolved,project)[0],"Changed validation inputs")
    immutable(archive_path,data)
    need(archive_path.parent==KIT and archive_path.suffix==".zip" and zipfile.is_zipfile(archive_path),
         "Invalid final kit path")
    result=dict(files=len(payload),bytes=len(data),sha256=sha(archive_path),pack=json.loads(payload["local-check.json"])["pack"],
                passed=scripts,local_only=True,ngc_authorized=False)
    immutable(KIT/("verified-project.json" if project else "verified-resolved.json" if resolved else "verified.json"),json.dumps(result,indent=2).encode())
    print(result)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--rscript",default="Rscript")
    ap.add_argument("--resolved",action="store_true")
    ap.add_argument("--project",action="store_true")
    args=ap.parse_args()
    run(args.rscript,args.resolved,args.project)
