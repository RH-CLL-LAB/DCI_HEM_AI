"""Compile the project-confirmed Danish pathology labels from the immutable January release."""
import hashlib
import json
from compile_reference import (WORK, RUN, PATO, PATH, HEADER, PINS, need, read_json, sha, read_csv,
                               immutable, csv_bytes, openpyxl)
from quality_resolved import PIN as BASE_PIN, CURRENT
from resolve_release import R2,verify_files

PROJECT=RUN/"config/i25-project"
CREDIT="Project-confirmed Kodetekst. The publisher's full text conflicts with the original amendment and is excluded from lookup. Patobank, October 2019, page 8."
CODES={"FE14K0":("797","CSF1R mutation ikke påvist"),"FE13M0":("572","CEBPA mutation ikke påvist")}
EDITION="patoSnoMed-2027-01"
START,END="1940-01-01","2500-01-01"
PROOF="https://www.patobank.dk/wp-content/uploads/2019/11/nye-10-2019.pdf"
CONFLICT="https://www.patobank.dk/kodebog/?tag=all_F"
ROUND_PIN="4ba7a3e1f93699b011bfb439cec6f09c5a383fef125f4055fa5c7cd10a6bf097"


def original():
    need(sha(PATO)==PINS[PATO],"Pathology release changed. Reopen this decision.")
    book=openpyxl.load_workbook(PATO,read_only=True,data_only=True,keep_links=False)
    try:
        entries=book.active.values
        names=next(entries)
        selected=[]
        for n,raw in enumerate(entries,2):
            r=dict(zip(names,raw,strict=True))
            if r["SKSkode"] in CODES:
                selected.append((r["SKSkode"],str(n),str(r["DatoFra"]),str(r["DatoTil"]),
                                 r["Kodetekst"],r["Fuldtekst"]))
        expected=[(k,i,START.replace("-",""),END.replace("-",""),text,CODES["FE13M0"][1])
                  for k,(i,text) in CODES.items()]
        need(sorted(selected)==sorted(expected),"Code, label, date or conflicting text changed")
    finally:
        book.close()


def apply_decision(rows):
    seen=set()
    for r in rows:
        if r["system"]==PATH and r["code"] in CODES:
            code=r["code"]
            index,label=CODES[code]
            need(code not in seen and (r["edition"],r["start"],r["end"],r["source_row"])==
                 (EDITION,START,END,index),"Scope mismatch")
            seen.add(code)
            if code=="FE14K0":
                need(r["reason"]=="conflicting_markers" and r["disposition"]=="hold"
                     and not any(r[k] for k in ("label","full","axis","unit","context")),"Expected held marker")
                # The exact short label is confirmed. Never invent or index a corrected full label.
                r=dict(r,label=label,axis="F",disposition="display",reason="",notice=CREDIT)
            else:
                need(r["disposition"]=="display" and r["label"]==r["full"]==label,"CEBPA check failed")
        yield r
    need(seen==set(CODES),"Missing marker control")


def build():
    verify_files()
    need(sha(R2/"manifest.json")==BASE_PIN and sha(CURRENT/"receipt.json")==ROUND_PIN,"Stale parent")
    meta=read_json(R2/"manifest.json")
    need(sha(R2/"definitions.csv")==meta["csv_sha256"],"Parent CSV changed")
    original()
    rows=list(apply_decision(read_csv(R2/"definitions.csv")))
    need(len(rows)==46359 and all(r["disposition"]=="display" and r["label"] for r in rows),"Unexpected decision set")
    for code,(i,label) in CODES.items():
        need([r["code"] for r in rows if r["system"]==PATH and label in (r["label"],r["full"])]==[code],
             "Wrong marker association")
    fields=HEADER+["notice"]
    raw=csv_bytes(fields,([r[k] for k in fields] for r in rows))
    immutable(PROJECT/"definitions.csv",raw)
    decision=dict(schema="i25.project-display.1",system=PATH,edition=EDITION,scope="reference display only",
                  effective_from=START,effective_to=END,source_sha256=PINS[PATO],authority="Project confirmation",
                  source_field="Kodetekst",conflicting_field="Fuldtekst",external_discrepancy="open",
                  source_url=PROOF,other_source=CONFLICT,records=[
                     dict(code=k,source_row=i,label=t,page=8 if k=="FE14K0" else 6,
                          action="use_confirmed_short_text" if k=="FE14K0" else "confirm_unchanged")
                     for k,(i,t) in CODES.items()])
    immutable(PROJECT/"decision.json",json.dumps(decision,ensure_ascii=False,indent=2).encode())
    manifest=dict(meta,schema="i25.exact-reference.3",previous=BASE_PIN,eligible=46359,held=0,
                  authority="Release 2 plus one project-confirmed short text. No clinical assignment.",
                  decision_sha256=sha(PROJECT/"decision.json"),csv_sha256=sha(PROJECT/"definitions.csv"),
                  resolved=709,agent_resolved=708,project_resolved=1,external_conflicts=1)
    immutable(PROJECT/"manifest.json",json.dumps(manifest,sort_keys=True,indent=2).encode())
    print("Release 3",sha(PROJECT/"manifest.json"),"decision",manifest["decision_sha256"])


if __name__=="__main__":
    build()
