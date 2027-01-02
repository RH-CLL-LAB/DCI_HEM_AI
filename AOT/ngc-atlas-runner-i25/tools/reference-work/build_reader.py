"""Make a local static reader. Input restricted to the independently pinned reference pack."""
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from compile_reference import OUT, WORK, LAB, HEADER, need, read_json, read_csv, sha

PIN = "c0c6961d42152848b63ee83ae6b5bd9698415df73c77a28d12e34c66a8da156a"
READER = WORK.parent/"reference-reader"


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def bucket(code):
    result = 0
    for ch in code:
        result = (result * 31 + ord(ch)) % 64
    return result


def build(resolved=False,project=False):
    resolved=resolved or project
    source,pin,target,columns = OUT,PIN,READER,HEADER
    if resolved:
        from resolve_release import R2,verify_files
        verify_files()
        source,pin,target,columns = R2,"9d24eb6b41d7dba776d46faf467e3a132a4cc76769a6ad46a6ce760c6f83b8a2",R2/"web",HEADER+["notice"]
    if project:
        from project_display import PROJECT
        source,pin,target=PROJECT,"55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae",PROJECT/"web"
    need(sha(source/"manifest.json") == pin, "Unverified release")
    manifest = read_json(source/"manifest.json")
    need(sha(source/"definitions.csv") == manifest["csv_sha256"], "Unverified definitions")
    bins = defaultdict(list)
    for row in read_csv(source/"definitions.csv"):
        key = ("n" if row["system"] == LAB else "p") + str(bucket(row["code"]))
        bins[key].append([row[k] for k in columns[2:]])
    blobs = {}
    sections = {}
    for name in sorted(bins):
        payload = compact(bins[name])
        sections[name] = hashlib.sha256(payload).hexdigest()
        blobs["data/"+name+".js"] = b'receive("' + name.encode() + b'",' + payload + b');'
    blobs["index.js"] = b"const sections=Object.freeze(" + compact(sections) + b");"
    blobs["index.html"] = (WORK/"reader.html").read_bytes().replace(b"{{digest}}", pin.encode())
    if resolved:
        status=("46,359 definitions available · 1 project clarification" if project else
                "46,358 definitions available · 1 held for review")
        blobs["index.js"] += b"window.i25Resolved="+compact(status)+b";"
        html=blobs["index.html"].decode()
        for a,b in (
            ("45,650 definitions available · 709 held for review",status),
            ("Thirty changed definitions are held.","All 30 revised short definitions were checked in LabTerm. They apply to the current snapshot only."),
            ("LabTerm was checked separately for four public examples. ",""),
            ("The 679 different short and full text pairs require review.","Of 679 differing label pairs, 678 are shown verbatim with cautions. One conflicting marker pair remains withheld."),
            ("<main><h1>",'<main><nav aria-label="Atlas navigation"><a href="../DALYCARE_atlas.html">← Atlas home</a> &nbsp; <a href="../DALYCARE_clinical.html#laboratory/lab-npu">Retained laboratory evidence</a> &nbsp; <a href="../DALYCARE_clinical.html#laboratory/lab-pathology">Pathology sources</a></nav><h1>'),
            ('<button data-code="FE14K0">','<button data-code="NPU26944">Updated analyte</button><button data-code="M93969">Paired labels</button><button data-code="FE14K0">'),
            ("</style>",'''nav{margin-bottom:1.2rem}a{color:#09564f;font-weight:600}
.advisory{padding:.75rem;background:#fff2d6;color:#633f00;border-left:3px solid #ae6f00}
.embedded header,.embedded footer,.embedded nav,.embedded h1,.embedded h1+p,.embedded #panel,.embedded details{display:none}
.embedded main{padding:.15rem .65rem}.embedded #status{margin-top:.7rem}.embedded article{margin:.5rem 0;padding:1rem}
</style>''')):
            need(html.count(a)==1,"Review reader template change")
            html=html.replace(a,b)
        if project:
            html=html.replace("One conflicting marker pair remains withheld.",
                "For one pair the project confirmed the short label against the October 2019 amendment. The conflicting full text is excluded.")
            html=html.replace('<button data-code="FE14K0">Text on hold</button>',
                '<button data-code="FE14K0">FE14K0 · CSF1R</button><button data-code="FE13M0">FE13M0 · CEBPA</button>')
            need("Text on hold" not in html and "FE13M0 · CEBPA" in html,"Missing project examples")
        blobs["index.html"]=html.encode()
    blobs["reader.js"] = (WORK/"reader.js").read_bytes()
    if project:
        # A confirmed short label is not an authoritative repair of the publisher's second field.
        js=blobs["reader.js"].decode()
        need(js.count("if(full!==label)")==2,"Unexpected paired label template")
        js=js.replace("if(full!==label)","if(full&&full!==label)")
        js=js.replace("      add(card,'p',label);","      if(!full&&!lab())add(card,'strong','Kodetekst · project-confirmed short label');\n      add(card,'p',label);")
        blobs["reader.js"]=js.encode()
    cold = sum(len(blobs[k]) for k in ("index.html","index.js","reader.js"))
    worst = cold + max(len(blobs["data/"+name+".js"]) for name in bins)
    need(worst<=524288 and len(bins)==128, "Route budget or coverage failed")
    inventory = {name: hashlib.sha256(data).hexdigest() for name,data in blobs.items()}
    blobs["manifest.json"] = json.dumps(dict(pack=pin, cold=cold, max_exact=worst,
                                             files=inventory), indent=2).encode()
    (target/"data").mkdir(parents=True,exist_ok=True)
    for name, data in blobs.items():
        dest = target/name
        need(not dest.is_symlink() and dest.resolve().is_relative_to(target.resolve()),"Unsafe output")
        dest.write_bytes(data)
        need(dest.read_bytes()==data, "Failed write")
    print("Local reader", len(blobs), "files, cold", cold, "bytes, largest exact lookup", worst,
          "SHA-256",sha(target/"manifest.json"))


if __name__=="__main__":
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument("--resolved",action="store_true")
    ap.add_argument("--project",action="store_true")
    args=ap.parse_args()
    build(args.resolved,args.project)
