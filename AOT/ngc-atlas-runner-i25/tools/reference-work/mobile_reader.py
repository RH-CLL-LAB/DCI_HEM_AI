"""Make a presentation-only copy of each pinned project reader. Never edit its evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
PARENTS={6:"e746356e5165beba07a76027713a7ba274e42dffe3258ccab1db552ab70fcb6a",
         73:"c84e99319443385f28ff03b0979c7f7a08619607c49c01316de10cca55db2e35"}
CSS="atlas-workspace.css"
BUDGET="loading-budget.json"
PUBLIC="public-manifest.json"
HOME={"home","research evidence","home with embedded exact definition"}
SHEET="f215577978bed4869e480031ef44b92aa54ea58a4092532d77949a51ce97dab0"
EXTRA=b"""/* Keep search visible at 320px with doubled text and wrapped navigation. */
@media(max-width:480px){
 .ws-active nav .shell{gap:0 .45rem}
 .ws-active nav a{display:flex;align-items:center;min-height:44px;padding:.1rem 0;line-height:1.2}
 .ws-active #workspace .ws-intro label{line-height:1.2}
 .ws-active #workspace .ws-intro h1{margin-bottom:.2rem}
 .ws-active .ws-details{margin:.25rem 0;padding:.25rem .4rem}
 .ws-active .ws-details summary{line-height:1.2;min-height:44px}
 .ws-active .ws-details:not([open]) summary{margin-bottom:0}
 #workspace #research-query{padding:.4rem .55rem;min-height:44px}
}
"""


def need(value):
    if not value:
        raise ValueError("Unverified presentation copy")


def digest(data):
    return sha256(data).hexdigest()


def encode(info):
    return json.dumps(info,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()


def build(n,create=False):
    old=ROOT/f"integrated-{n}-project"/"site.zip"
    final=ROOT/f"reader-{n}"
    need(digest(old.read_bytes())==PARENTS[n])
    with zipfile.ZipFile(old) as z:
        need(len(set(z.namelist()))==len(z.namelist()))
        files={k:z.read(k) for k in z.namelist()}
    need(digest(files[CSS])==SHEET and len(files) in (918,1052))
    catalog=json.loads(files["metadata/catalog.json"])
    need(catalog["synthetic_validation"] is True and len(catalog["dictionary"]["sources"])==n)
    current=files[CSS]+EXTRA
    original=json.loads(files[PUBLIC])
    budget=json.loads(files[BUDGET])
    need(original["build_id"]==budget["build_id"]==catalog["build_id"])
    need(len(original["files"])+1==len(files) and {e["path"] for e in original["files"]}==files.keys()-{PUBLIC})
    changed=[]
    for route in budget["routes"]:
        if route["route"] in HOME:
            route["bytes"]+=len(EXTRA)
            changed.append(route["route"])
        need(0<route["bytes"]<=budget["limit"]==524288)
    need(set(changed)==HOME and len(changed)==len(HOME))
    files[CSS]=current
    files[BUDGET]=encode(budget)
    for entry in original["files"]:
        k=entry["path"]
        need(all(p not in ("",".","..") for p in k.split("/")) and ":" not in k and chr(92) not in k)
        data=files[k]
        if k in (CSS,BUDGET):
            entry.update(bytes=len(data),sha256=digest(data))
        need(entry["bytes"]==len(data) and entry["sha256"]==digest(data))
    files[PUBLIC]=encode(original)
    if create:
        need(not final.exists())
        folder=Path(tempfile.mkdtemp(prefix=".reader-",dir=ROOT))
        site=folder/"site"
        site.mkdir()
        with zipfile.ZipFile(folder/"site.zip","x",compression=zipfile.ZIP_DEFLATED) as z:
            for k,raw in sorted(files.items()):
                path=site/k
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open("xb") as out:
                    out.write(raw)
                z.writestr(zipfile.ZipInfo(k,(2027,1,2,0,0,0)),raw,compress_type=zipfile.ZIP_DEFLATED)
    else:
        folder=final
        site=folder/"site"
        need((ROOT/"runner/inst/templates"/CSS).read_bytes()==current)
    need(not site.is_symlink() and {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()}==files.keys())
    with zipfile.ZipFile(folder/"site.zip") as z, zipfile.ZipFile(old) as base:
        need(len(z.namelist())==len(files) and set(z.namelist())==files.keys())
        delta=set()
        for k,raw in files.items():
            need(not (site/k).is_symlink() and (site/k).read_bytes()==z.read(k)==raw)
            if raw!=base.read(k):
                delta.add(k)
        need(delta=={CSS,BUDGET,PUBLIC})
    report=dict(scope="synthetic_local_reader_only",sources=n,build_id=catalog["build_id"],
                parent_zip=PARENTS[n],zip_sha256=digest((folder/"site.zip").read_bytes()),
                changed=sorted(delta),tables_unchanged=len(catalog["tables"]),files=len(files),
                css_sha256=digest(current),max_route=max(r["bytes"] for r in budget["routes"]),
                collection_authorised=False,transfer_authorised=False)
    receipt=folder/"presentation.json"
    if create:
        with receipt.open("xb") as out:
            out.write(json.dumps(report,indent=2).encode())
        need(not final.exists())
        folder.rename(final)
    else:
        need(json.loads(receipt.read_bytes())==report)
    print("PASS",n,"sources, exactly three presentation files changed,",report["tables_unchanged"],
          "tables unchanged, maximum",report["max_route"],flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--create",action="store_true",help="Create new local readers once")
    args=ap.parse_args()
    for n in (73,6):
        build(n,args.create)
