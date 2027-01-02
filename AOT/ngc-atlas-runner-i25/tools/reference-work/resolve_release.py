"""Compile the second immutable I25 release from three checked votes and original publications."""
from collections import Counter
import json
from pathlib import Path
from compile_reference import (WORK, RUN, OUT, NPU, LAB, PATH, HEADER, ATTRIBUTION, immutable,
                               sha, need, read_csv, read_json, matched_rows, csv_bytes)
from quality_round import PACK, ROUND, PINS, key, keyed, literal

REV = WORK/"resolution"
R2 = RUN/"config/i25-resolved"
COMMIT = "d9fecad6359611f875c7ce445e3cdfe40c6cd6604282765fb22cd7459e943446"
CROSS = "2fad7bc3dffaafc83762083b1ff43bba275fca5721a06af2122f0744a6d13530"
ORIGINAL = "8fc984a4431c8abafbec639fc9d8d4390a006dad48ec39718fb6f9909872a5ee"
REVIEWERS = ("a","b","third")
CONFLICT = (PATH,"797")
WARN = {
 "6071":"There is a spelling irregularity in the full label. Both alternatives remain uncertain.",
 "6865":"The full label names metastasis. The short label uses a broader abbreviation. Origin remains uncertain.",
 "7083":"Only the full label specifies nuclear features. Keep the two descriptions separate.",
 "7332":"The full label adds intraepithelial wording. This is a closed historical interval.",
 "7787":"The publisher repeats an uncertainty phrase in the full text. It is reproduced verbatim.",
 "9373":"Fusion positivity appears only in the full text. The short label alone cannot establish fusion status.",
 "9385":"Fusion positivity appears only in the full text. The short label alone cannot establish fusion status.",
 "9871":"Similar wording is used for another code. Identify this version by its code and dates.",
 "9875":"Another code shared this short label. Match by literal code and date only.",
 "9877":"Spacing distinguishes similar published labels. Use only the exact code and date.",
 "10278":"The full text runs an acronym and conjunction together. Another code uses similar wording.",
 "11102":"The full text supplies additional locus information. Do not infer this detail from the abbreviation.",
 "11103":"Incomplete remission appears only in the full label for this interval. Do not infer status from the short text.",
 "11113":"The short marker is truncated in the publication. Both fields are preserved verbatim.",
 "11118":"The short marker is truncated in the publication. Both fields are preserved verbatim.",
 "17805":"The two labels use different grammatical number. Both retain the original negations.",
}
def caution(system, row):
    if (system,row)==CONFLICT:
        return "The two published fields identify different genes. Definition withheld pending a publisher correction."
    if system==LAB:
        if row in ("9333","9430","25711"):
            return ("The revised analyte now specifies diphosphate. Current snapshot only. "
                    "Do not pool with the earlier wording or substitute a retired identifier.")
        if row=="25788":
            return "Current spelling checked in LabTerm. The earlier snapshot retains its own wording."
        return "The current release uses allergen wording. Earlier definitions remain separate. No historical equivalence inferred."
    return WARN.get(row,"Read the paired publisher fields in this interval. The short label may omit detail.")


def lab_checks(checks):
    # Comparison with the transcribed public LabTerm EN search results, not an authentication scheme.
    verified=set()
    for i,r in enumerate(read_csv(NPU),2):
        digits=r["npu_code"][3:]
        if digits not in checks:
            continue
        need(r["active"]=="1" and r["current_version"]=="true" and r["change_comment"]=="Name changed",
             "Unexpected IFCC status")
        z=0
        for char in "|".join((digits,r["short_definition"],r["change_date"][:10],"Active","Name changed")):
            z=(257*z+ord(char))%18446744073709551557
        need(checks[digits]==f"{z:016x}","LabTerm comparison mismatch")
        verified.add((LAB,str(i)))
    need(len(checks)==len(verified)==30,"Incomplete LabTerm checks")
    return verified


def verify_files():
    for path,pin in (("commitments.json",COMMIT),("cross-review.json",CROSS)):
        need(sha(REV/path)==pin,"Untrusted commitments")
        for file,digest in read_json(REV/path).items():
            need(sha(WORK/file)==digest,"Review integrity failure")
    need(sha(OUT/"manifest.json")==PACK and sha(ROUND/"receipt.json")==ORIGINAL,"Stale parent")
    need(sha(OUT/"definitions.csv")==read_json(OUT/"manifest.json")["csv_sha256"],"Stale definitions")
    need(sha(WORK/"review/pending.csv")==read_json(ROUND/"receipt.json")["pending_sha256"],"Stale queue")
    need(not any((WORK/"review").rglob("next-build.json")),"Reconcile recorded feedback before rebuilding")
    for path,pin in PINS.items():
        need(sha(WORK/path)==pin,"Stale first round")
    checked=lab_checks(dict(x.split() for x in (REV/"labterm-checks.txt").read_text().splitlines()))
    votes={}
    for name in ("votes","final"):
        votes[name]=[keyed(WORK/("resolution-"+r)/(name+".csv")) for r in REVIEWERS]
    keys=set(votes["final"][0])
    for ballot in votes["votes"]+votes["final"]:
        need(len(ballot)==709 and set(ballot)==keys and all(r["action"] in ("hold","display")
             and r["reason"].strip() for r in ballot.values()),"Bad ballot")
    need(checked=={k for k in keys if k[0]==LAB},"Wrong LabTerm sample")
    return votes


def disposition(k,ballots):
    # A peer veto survives. No number of display votes may clear the marker conflict.
    if k==CONFLICT or any(b[k]["action"]!="display" for b in ballots):
        return "hold"
    return "display"


def compile_rows(votes):
    rows=[]
    previous=set()
    disputes=set()
    for raw,prior in zip(matched_rows(),read_csv(OUT/"definitions.csv"),strict=True):
        k=raw[0],raw[2]
        if raw[11]=="display":
            need(raw==list(prior.values()),"Original displayed text drift")
            rows.append(raw+[""])
            continue
        need(list(prior.values())==raw[:6]+[""]*5+raw[11:],"Parent hold mismatch")
        previous.add(k)
        if len({v[k]["action"] for v in votes["votes"]})!=1:
            disputes.add(k)
        decision=disposition(k,votes["final"])
        if decision=="hold":
            need(k==CONFLICT and raw[3]=="FE14K0","Unexpected veto. Reassess release before writing")
            new=raw[:6]+[""]*5+["hold","conflicting_markers"]
        else:
            need(raw[6] and raw[7],"Incomplete publisher pair")
            new=raw[:11]+["display",""]
        rows.append(new+[caution(*k)])
    need(previous==set(votes["final"][0]),"Hold set changed")
    need(disputes=={(PATH,n) for n in WARN}|{(LAB,x) for x in ("9333","9430","25711")},"Disputes changed")
    need(Counter((r[0],r[11]) for r in rows)=={(LAB,"display"):25812,(PATH,"display"):20546,(PATH,"hold"):1},
         "Unexpected decision totals")
    return rows


def build():
    votes=verify_files()
    rows=compile_rows(votes)
    data=csv_bytes(HEADER+["notice"],rows)
    immutable(R2/"definitions.csv",data)
    parent=read_json(OUT/"manifest.json")
    doc=dict(parent,schema="i25.exact-reference.2",previous=PACK,eligible=46358,held=1,
             csv_sha256=sha(R2/"definitions.csv"),initial_votes_sha256=COMMIT,
             cross_review_sha256=CROSS,round_01=ORIGINAL,labterm_checked=30,
             authority="paired published fields, current NPU only, dated Danish pathology only",
             reassessed=709,resolved=708)
    immutable(R2/"manifest.json",json.dumps(doc,indent=2,sort_keys=True).encode())
    print("Release 2",sha(R2/"manifest.json"),"display",doc["eligible"],"hold",doc["held"])
    return rows


if __name__=="__main__":
    build()
