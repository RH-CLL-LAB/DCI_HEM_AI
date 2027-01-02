"""Match both generated archives to their synthetic parents and to the resolved release."""
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile
from compile_reference import WORK, need, read_json, sha, immutable
from quality_resolved import PIN

ROOT=WORK.parent
WEB="67c6634a5d09d0364abd28837a3f179d86ce68cc6561c54f7405fd36a5f3b671"


def read_rows(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""),strict=True))


def coverage(old,new):
    a,b=read_rows(old),read_rows(new)
    need(len(a)==len(b) and len(a)>1,"Changed coverage length")
    removed=0
    for before,after in zip(a,b,strict=True):
        flag=after.pop("availability_privacy_status")
        if flag:
            need(flag=="registry_identity_only" and after["value_privacy_status"]=="protected_field" and
                 after["coverage_basis"]=="person_supported_label_only" and before["year"] in {"2024","2025"} and
                 after["year"]=="","Unexpected change of scope")
            before["year"]=""
            removed+=1
        need(after==before,"Unexpected evidence or release change")
    need(removed==2,"Unexpected masking delta")
    return removed


def verify(n,project=False):
    folder=ROOT/("integrated-"+str(n))
    previous=ROOT/"upgrade-test"/("upgraded-73-bound" if n==73 else "upgraded-bound")
    pin,web=PIN,WEB
    if project:
        previous,folder=folder,folder.with_name(folder.name+"-project")
        pin="55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae"
        web="1f3313039d1843c6ee4cf6eac7b5a5c143864d1f89543147f65292ac8d17d4e8"
        parent=read_json(previous/"verification.json")
        need(parent["pack"]==PIN and parent["zip_sha256"]==sha(previous/"site.zip"),"Changed previous release")
    site=folder/"site"
    manifest=read_json(site/"public-manifest.json")
    ref=manifest["display_reference"]
    need(ref["inventory"]==web and ref["pack"]==pin and ref["purpose"]=="definition_only" and
         ref["observation"]=="not_collected","Wrong release")
    files={r["path"]:r for r in manifest["files"]}
    need(len(files)==len(manifest["files"]) and files["reference/manifest.json"]["sha256"]==web,"Bad inventory")
    for f in files:
        need(re.fullmatch("[a-zA-Z0-9._/-]+",f) and all(t not in ("",".","..") for t in f.split("/")),
             "Unsafe archive member")
        need(not re.search(r"review-items|decision[s-]|votes[.]|answer-key|reviewer/|next-build|pending[.]",f,re.I),
             "Unapproved review artifact")
    with zipfile.ZipFile(folder/"site.zip") as new, zipfile.ZipFile(previous/"site.zip") as old:
        need(set(new.namelist())==set(files)|{"public-manifest.json"} and len(new.namelist())==len(files)+1,
             "Unexpected archive entries")
        need(new.read("public-manifest.json")==(site/"public-manifest.json").read_bytes(),"Manifest drift")
        for filename,entry in files.items():
            body=new.read(filename)
            need(len(body)==entry["bytes"] and hashlib.sha256(body).hexdigest()==entry["sha256"],"Archive corruption")
        a,b=[json.loads(z.read("metadata/catalog.json")) for z in (old,new)]
        need(a["synthetic_validation"] is b["synthetic_validation"] is True and a["build_id"]!=b["build_id"]
             and b["build_id"]==manifest["build_id"] and len(b["dictionary"]["sources"])==n,"Build scope changed")
        for name in ("run_id","parent_build_id","terminology","outcomes","runner_release","build_origin"):
            need(a[name]==b[name],"Changed retained provenance "+name)
        source,target=[{r["id"]:r for r in j["tables"]} for j in (a,b)]
        need(len(source)==len(target)==155 and source.keys()==target.keys(),"Table inventory changed")
        identical=masked=0
        for table,t in target.items():
            prev=source[table]
            x,y=old.read(prev["csv"]),new.read(t["csv"])
            need(hashlib.sha256(x).hexdigest()==prev["sha256"] and hashlib.sha256(y).hexdigest()==t["sha256"],
                 "Unverified table")
            if table=="atlas_temporal_coverage_years" and not project:
                masked=coverage(x,y)
            else:
                need(x==y,"Retained data changed "+table)
                identical+=1
        js=json.loads(new.read("reference/manifest.json"))
        need(js["pack"]==pin and len(js["files"])==131,"Wrong embedded reader")
        for k,digest in js["files"].items():
            need(files["reference/"+k]["sha256"]==digest,"Embedded reader drift")
        budget=json.loads(new.read("loading-budget.json"))
        worst=max(r["bytes"] for r in budget["routes"])
        need(worst<=524288,"Route budget")
    return dict(sources=n,build_id=manifest["build_id"],pack=pin,archive_files=len(files)+1,
                unchanged_tables=identical,protected_year_labels_removed=masked,
                routes=len(budget["routes"]),max_route_bytes=worst,zip_sha256=sha(folder/"site.zip"))


if __name__=="__main__":
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument("--project",action="store_true")
    project=ap.parse_args().project
    for n in (6,73):
        result=verify(n,project)
        print(result)
        immutable(ROOT/("integrated-"+str(n)+("-project" if project else ""))/"verification.json",json.dumps(result,indent=2).encode())
