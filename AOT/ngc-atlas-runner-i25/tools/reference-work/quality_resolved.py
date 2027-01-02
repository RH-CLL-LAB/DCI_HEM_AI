"""A bounded review of newly resolved entries. The old queue stays frozen for replay."""
import json
from compile_reference import (WORK,OUT,LAB,PATH,ATTRIBUTION,read_csv,read_json,need,immutable,csv_bytes,sha)
from quality_round import literal,stable,FORM,key
from resolve_release import R2,verify_files,COMMIT,CROSS,CONFLICT,ORIGINAL

CURRENT=WORK/"review/round-02"
PIN="9d24eb6b41d7dba776d46faf467e3a132a4cc76769a6ad46a6ce760c6f83b8a2"
SEED="I25-reviewed-definitions-02"
FIELDS=["decision_id","type","classification","edition","identifier","source_row","source_start","source_end",
        "short_definition","full_definition","notice","scope","credit"]


def produce_resolved():
    votes=verify_files()
    need(sha(R2/"manifest.json")==PIN and
         sha(R2/"definitions.csv")==read_json(R2/"manifest.json")["csv_sha256"],"Untrusted pack")
    previous={key(x) for x in read_csv(OUT/"definitions.csv") if x["disposition"]=="hold"}
    groups={(LAB,True):[],(LAB,False):[],(PATH,True):[],(PATH,False):[]}
    pending=[]
    for r in read_csv(R2/"definitions.csv"):
        k=key(r)
        if k not in previous:
            continue
        previous.remove(k)
        active = r["disposition"]=="display"
        need(active==(k!=CONFLICT),"Unverified decision")
        uid="R2-"+stable(PIN,r)[:24]
        line=[uid,"sample" if active else "exception",r["system"],r["edition"],"Code "+r["code"],
              "Row "+k[1],"From "+r["start"] if r["start"] else "Unknown",
              "Through "+r["end"] if r["end"] else "",
              r["label"],r["full"],r["notice"],"Definition display only",ATTRIBUTION]
        if active:
            dispute=len({v[k]["action"] for v in votes["votes"]})!=1
            groups[r["system"],dispute].append(list(map(literal,line)))
        else:
            pending.append(list(map(literal,line)))
    need(not previous and len(pending)==1,"Review scope changed")
    sample=[]
    for group,rows in groups.items():
        rows.sort(key=lambda x:stable(SEED,x[0]))
        sample.extend(rows[:2 if group==(PATH,True) else 1])
    items=sample+pending
    need(len(items)==len(set(r[0] for r in items))==6,"Bad review size")
    immutable(CURRENT/"review-items.csv",csv_bytes(FIELDS,items,True))
    immutable(CURRENT/"decisions-template.csv",csv_bytes(FORM,[[r[0],"",""] for r in items],True))
    immutable(CURRENT/"pending.csv",csv_bytes(FIELDS,pending,True))
    receipt=dict(seed=SEED,pack=PIN,original_round=ORIGINAL,initial=COMMIT,final=CROSS,
                 review_sha256=sha(CURRENT/"review-items.csv"),
                 form_sha256=sha(CURRENT/"decisions-template.csv"),
                 pending_sha256=sha(CURRENT/"pending.csv"),resolved=708,held=1,quality_samples=5,exceptions=1)
    immutable(CURRENT/"receipt.json",json.dumps(receipt,sort_keys=True,indent=2).encode())
    print("Quality receipt",sha(CURRENT/"receipt.json"))


if __name__=="__main__":
    produce_resolved()
