"""Workstation-only quality sampling. Never import decisions in the reader or at collection time."""
import argparse
import hashlib
import json
from pathlib import Path
from compile_reference import (WORK, OUT, OLD, LAB, PATH, ATTRIBUTION, HEADER, read_csv, read_json,
                               csv_bytes, immutable, need, sha, matched_rows)

PACK = "c0c6961d42152848b63ee83ae6b5bd9698415df73c77a28d12e34c66a8da156a"
PINS = {
    "triage-a/triage.csv": "0bbbe3c285097846ecc71990abc32a15c04ca4e74524a9e890c4cc073bbf4267",
    "triage-b/triage.csv": "cbccd9dcc6ec56d3bab5c323cd85b50236827a2971102bfd56ac5dc2a32d02f8",
    "adjudicator/priorities.csv": "83b5c1c6fbdac948c6d2b5931c3b2e98460ee002be7684d23e45030a995f7e2c",
}
COLUMNS = ["decision_id","type","classification","edition","identifier","source_row","source_start",
           "source_end","proposed_code_text","comparison","comparison_text","context","unit","risk_a",
           "risk_b","priority","issue","scope","credit"]
FORM = ["decision_id","decision","reason"]
SEED = "I25-reference-review-01"
ROUND = WORK / "review" / "round-01"


def stable(*items):
    return hashlib.sha256(json.dumps(items,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def key(r):
    return r["system"],r["source_row"]


def literal(s):
    # Prevent spreadsheet formula evaluation without altering the underlying source.
    if not s:
        return ""
    return "Text | "+s if s.lstrip().startswith(("=","+","-","@")) or s[0].isspace() else s


def keyed(path):
    records = list(read_csv(path))
    out = {key(r):r for r in records}
    need(len(records)==len(out),"Duplicate source row")
    return out


def produce():
    need(sha(OUT/"manifest.json")==PACK and sha(OUT/"definitions.csv")==read_json(OUT/"manifest.json")["csv_sha256"],
         "Changed evidence")
    for p,digest in PINS.items():
        need(sha(WORK/p)==digest,"Changed priority evidence")
    a,b,p = (keyed(WORK/file) for file in PINS)
    old = {r["npu_code"]:r for r in read_csv(OLD)}
    entries = [dict(zip(HEADER,row,strict=True)) for row in matched_rows()]
    holds = [r for r in entries if r["disposition"]=="hold"]
    need(len(holds)==709 and {key(r) for r in holds}==a.keys()==b.keys()==p.keys(), "Incomplete triage")
    need(sorted(int(r["rank"]) for r in p.values())==list(range(1,710)), "Priority rank failure")
    holds.sort(key=lambda r:int(p[key(r)]["rank"]))
    sample = []
    for system,quota in ((LAB,3),(PATH,2)):
        pool = [r for r in entries if r["disposition"]=="display" and r["system"]==system]
        pool.sort(key=lambda r:stable(SEED,PACK,system,r["source_row"]))
        sample.extend(pool[:quota])
    def item(r):
        k=key(r)
        held=k in p
        event="exception" if held else "sample"
        triage=p.get(k,{})
        compare="Full text in same release"
        other=r["full"]
        if held and k[0]==LAB:
            compare="Earlier IFCC short definition"
            other=old[r["code"]]["short_definition"]
        uid="R-"+stable(PACK,r,other,triage,a.get(k),b.get(k))[:24]
        vals=[uid,event,r["system"],r["edition"],"Code "+r["code"],"Row "+k[1],
              "From "+r["start"] if r["start"] else "Unknown","Through "+r["end"] if r["end"] else "",
              r["label"],compare,other,r["context"],r["unit"],a.get(k,{}).get("risk",""),
              b.get(k,{}).get("risk",""),triage.get("risk",""),triage.get("category","Exact transcription"),
              "Display only. No observation or local meaning.",ATTRIBUTION]
        return [literal(v) for v in vals]
    candidates=list(map(item,holds))
    selected=list(map(item,sample))+candidates[:5]
    need(len(selected)==len({r[0] for r in selected})==10,"Invalid selection")
    immutable(ROUND/"review-items.csv",csv_bytes(COLUMNS,selected,True))
    immutable(WORK/"review/pending.csv",csv_bytes(COLUMNS,candidates,True))
    immutable(ROUND/"decisions-template.csv",csv_bytes(FORM,[[r[0],"",""] for r in selected],True))
    receipt=dict(seed=SEED,pack=PACK,inputs=PINS,review_sha256=sha(ROUND/"review-items.csv"),
                 form_sha256=sha(ROUND/"decisions-template.csv"),pending_sha256=sha(WORK/"review/pending.csv"),
                 matched=sum(a[k]["risk"]==b[k]["risk"] for k in a),
                 held=len(holds),quality_samples=len(sample),exceptions=5)
    immutable(ROUND/"receipt.json",json.dumps(receipt,sort_keys=True,indent=2).encode())
    print("Round SHA-256",sha(ROUND/"receipt.json"))


def record(form,receipt_pin,output,resolved=False,project=False):
    # Record human feedback as a separate next-build control, never mutate an existing release.
    need(not (resolved and project),"Select one review round")
    if project:
        from quality_project import PIN, verified_samples, submitted_form
        pack,count=PIN,5
        selections=verified_samples(receipt_pin)
        responses,form_hash=submitted_form(form)
        # Keep new feedback out of the three immutable rounds.
        dest=output.resolve()
        root=(WORK/"review").resolve()
        need(dest.is_relative_to(root) and dest!=root and
             not dest.relative_to(root).parts[0].lower().startswith("round-"),
             "Choose an unused review output outside frozen rounds")
    else:
        current,pack,path,pending,count=ROUND,PACK,OUT,WORK/"review/pending.csv",10
        if resolved:
            current=WORK/"review/round-02"
            pack="9d24eb6b41d7dba776d46faf467e3a132a4cc76769a6ad46a6ce760c6f83b8a2"
            path=OUT.parent/"i25-resolved"
            pending=current/"pending.csv"
            count=6
        need(sha(current/"receipt.json")==receipt_pin,"Unverified round")
        receipt=read_json(current/"receipt.json")
        need(receipt["pack"]==pack==sha(path/"manifest.json") and sha(current/"review-items.csv")==receipt["review_sha256"]
             and sha(pending)==receipt["pending_sha256"] and
             sha(path/"definitions.csv")==read_json(path/"manifest.json")["csv_sha256"],"Stale evidence")
        selections={r["decision_id"]:r for r in read_csv(current/"review-items.csv")}
        responses=list(read_csv(form))
        form_hash=sha(form)
    need(not output.exists() and not output.is_symlink() and output.resolve().is_relative_to((WORK/"review").resolve()),
         "Choose an unused review output")
    need(len(selections)==len(responses)==count and {r["decision_id"] for r in responses}==selections.keys(),
         "Missing, duplicate or stale decision")
    changed=[]
    for r in responses:
        need(list(r)==FORM and all(isinstance(v,str) for v in r.values()),"Invalid form")
        ref=selections[r["decision_id"]]
        why=r["reason"].strip()
        need(0<len(why)<=400 and literal(why)==why and all(x.isprintable() for x in why),
             "Use a short plain-text reason")
        action=r["decision"]
        need(action in ("accept","reject","defer"),"Use accept, reject or defer")
        if ref["type"]=="exception":
            state={"accept":"needs_authoritative_resolution","defer":"held","reject":"held_rejected"}[action]
        else:
            state={"accept":"confirmed","defer":"pending_sample","reject":"suspend_system_edition"}[action]
        changed.append(dict(decision_id=r["decision_id"],system=ref["classification"],edition=ref["edition"],
                            source_row=ref["source_row"],state=state,reason=why))
    blocked=sorted({r["system"] for r in changed if r["state"]=="suspend_system_edition"})
    result=dict(pack=pack,round_receipt=receipt_pin,form_sha256=form_hash,suspended_systems=blocked,
                decisions=changed,release_authorised=False,effective="next_eligible_rebuild_only")
    immutable(output/"next-build.json",json.dumps(result,sort_keys=True,indent=2).encode())
    return result


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--form",type=Path)
    edition=ap.add_mutually_exclusive_group()
    edition.add_argument("--resolved",action="store_true")
    edition.add_argument("--project",action="store_true",help="Round 03, project display pack")
    ap.add_argument("--receipt")
    ap.add_argument("--output",type=Path)
    args=ap.parse_args()
    if args.form:
        need(args.receipt and args.output,"Supply the original round digest and a fresh destination")
        result=record(args.form,args.receipt,args.output,args.resolved,args.project)
        print("Feedback recorded. Rebuild suspensions",len(result["suspended_systems"]))
    elif args.project:
        need(args.receipt is None and args.output is None,"Supply --form to record feedback")
        from quality_project import produce_project
        produce_project()
    elif args.resolved:
        from quality_resolved import produce_resolved
        produce_resolved()
    else:
        produce()
