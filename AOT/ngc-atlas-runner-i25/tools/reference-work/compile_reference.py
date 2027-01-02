"""Local Codex workstation only. Compile fixed public inputs, never local observations."""
import csv
import gzip
import hashlib
import io
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

import openpyxl

WORK = Path(__file__).resolve().parent
RUN = WORK.parent / "runner"
OLD = RUN / "config/terminology/ifcc-npu-retrieved-2026-10-14/official.csv.gz"
NPU = WORK / "incoming/ifcc-current.csv"
PATO = WORK / "incoming/patoSnoMed_2027-01.xlsx"
OUT = RUN / "config/i25-reference"
PINS = {
    WORK / "current-commitments.json": "1cf06de0300e1bed9d00165484ebdb55e58eedf20520df393fd9e93ce2a4e0c1",
    WORK / "adjudicator/ruling.csv": "fa2e4445f8435ec80fd9ac3391869e48500ad920430d5b7fbccb640118b59849",
    OLD: "53343ff2c503b74d16b67b79cb75cb1c99f7dd1ee081c296c5d245c194799c59",
    NPU: "b3123320d6b28ac4675c6fddee1e9c19af89cc7f44afe38573ce92a89b3cf2d4",
    PATO: "a7b2de2a84d335eb1ea0ad6a748c2ff8721eb9d7d06b345636e5953fd30d7bcc",
    WORK / "initial-commitments.json": "166900ae8c9beaa150c4d7e66d4923936da79e1f4c9f18d6844aa369f55313e2",
}
LAB = "IFCC-NPU"
PATH = "DK-PATO"
EDITIONS = {LAB: "ifcc-retrieved-2027-01-02", PATH: "patoSnoMed-2027-01"}
ATTRIBUTION = "NPU Terminology is the property of IFCC and IUPAC. Publication site www.labterm.dk. Danish pathology classification from SDS via Patobank."
HEADER = "system edition source_row code start end label full axis unit context disposition reason".split()
VOTE = "system source_row code start end label axis unit vote reason".split()


def need(ok, what):
    if not ok:
        raise ValueError(what)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def day(s):
    if s.startswith("0000-00-00"):
        return ""
    return date.fromisoformat(s[:10]).isoformat()


def npu(row, n):
    need(re.fullmatch("NPU[0-9]{4,5}", row["npu_code"]) and row["active"] == "1"
         and row["current_version"] == "true" and row["context_dependent"] in ("Ja", "")
         and not day(row["effective_to"]) and not row["replaced_by"], "Unexpected IFCC status")
    return [LAB, str(n), row["npu_code"], day(row["effective_from"]), "",
            row["short_definition"], row["system_short"], row["unit_short"], "match", ""]


def material():
    old = {}
    for n, row in enumerate(read_csv(OLD), 2):
        need(row["npu_code"] not in old, "Duplicate older key")
        old[row["npu_code"]] = row
        yield "old", npu(row, n), row["full_definition"], "", ""
    seen = set()
    for n, row in enumerate(read_csv(NPU), 2):
        code = row["npu_code"]
        need(code not in seen, "Duplicate IFCC key")
        seen.add(code)
        changed = code in old and any(row[k] != old[code][k] for k in ("short_definition", "full_definition"))
        yield "new", npu(row, n), row["full_definition"], row["context_dependent"], (
            "definition_changed" if changed else "")
    need((len(old), len(seen), len(seen - old.keys()), len(old.keys() - seen)) ==
         (25699, 25812, 114, 1), "Unexpected IFCC delta")
    wb = openpyxl.load_workbook(PATO, read_only=True, keep_links=False, data_only=True)
    try:
        need(wb.sheetnames == ["patoSnoMed 2027-01 fuldtekst"], "Unexpected pathology workbook")
        rows = wb.active.values
        headers = next(rows)
        need(len(set(headers)) == len(headers) == 20, "Unexpected pathology header")
        periods = {}
        for n, values in enumerate(rows, 2):
            row = dict(zip(headers, values, strict=True))
            c = row["SKSkode"]
            lo, hi = (date.fromisoformat(str(row[k])).isoformat() for k in ("DatoFra", "DatoTil"))
            need(row["Art"] == "sno" and len(c) == 6 and c[0] in "MÆFTSPJE" and lo <= hi,
                 "Invalid Danish pathology row")
            spans = periods.setdefault(c, [])
            need(all(a > hi or b < lo for a, b in spans), "Ambiguous pathology periods")
            spans.append((lo, hi))
            yield "old", [PATH, str(n), c, lo, hi, row["Kodetekst"], c[0], "", "match", ""], (
                row["Fuldtekst"]), "", ("text_difference" if row["Fuldtekst"] != row["Kodetekst"] else "")
        need(len(periods) == 18651, "Unexpected pathology key count")
    finally:
        wb.close()


def validate_reviews():
    for path, digest in PINS.items():
        need(sha(path) == digest, "Changed fixed input " + path.name)
    for name in ("initial", "current"):
        record = read_json(WORK / (name + "-commitments.json"))
        for file, digest in record["sha256"].items():
            need(sha(WORK / file) == digest, "Changed reviewer evidence")
        for a, b in ("ab", "ba"):
            prefix = "votes" if name == "initial" else "current"
            check = "challenge.json" if name == "initial" else "challenge-current.json"
            rev = read_json(WORK / ("reviewer-" + a) / check)
            need(rev["reviewer"] == a and rev["rows_checked"] == (46246 if name == "initial" else 25812)
                 and rev["disagreements"] == [] and rev["concerns"], "Incomplete cross-review")
            for who, field in ((a, "self_sha256"), (b, "peer_sha256")):
                need(rev[field] == record["sha256"][f"reviewer-{who}/{prefix}.csv"], "Unbound challenge")


def matched_rows():
    validate_reviews()
    ballots = {key: [read_csv(WORK / ("reviewer-" + a) / filename) for a in "ab"]
               for key, filename in (("old", "votes.csv"), ("new", "current.csv"))}
    decisions = {}
    for ruling in read_csv(WORK / "adjudicator/ruling.csv"):
        key = (ruling["system"], ruling["source_row"])
        need(key not in decisions and ruling["reason"], "Duplicate or missing adjudication")
        decisions[key] = ruling["action"]
    for phase, vote, full, context, reason in material():
        for stream in ballots[phase]:
            actual = next(stream, {})
            need(list(actual) == VOTE and list(actual.values()) == vote, "Vote failed independent replay")
        system, n, code, start, end, label, axis, unit = vote[:8]
        if phase == "old" and system == LAB:
            continue
        need(label and full and axis, "Incomplete definition")
        action = "hold" if reason else "display"
        need(decisions.pop((system, n), None) == action, "Adjudication mismatch")
        yield [system, EDITIONS[system], n, code, start, end, label, full, axis, unit,
               "yes" if context else "", action, reason]
    need(not decisions and all(next(it, None) is None for pair in ballots.values() for it in pair),
         "Extra vote or decision")


def csv_bytes(header, rows, bom=False):
    buff = io.StringIO(newline="")
    out = csv.writer(buff, lineterminator="\r\n", quoting=csv.QUOTE_ALL)
    out.writerow(header)
    out.writerows(rows)
    return buff.getvalue().encode("utf-8-sig" if bom else "utf-8")


def immutable(path, data):
    if path.exists():
        need(path.read_bytes() == data, "Refusing to overwrite existing edition " + path.name)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)


def compile_pack():
    rows = list(matched_rows())
    counts = Counter((r[0], r[11]) for r in rows)
    need(counts == {(LAB, "display"): 25782, (LAB, "hold"): 30, (PATH, "hold"): 679,
                    (PATH, "display"): 19868}, "Unexpected review totals")
    # Keep disputed texts in the local review area. The reference loader receives status only.
    public = [r if r[11] == "display" else r[:6] + ["", "", "", "", ""] + r[11:] for r in rows]
    immutable(OUT / "definitions.csv", csv_bytes(HEADER, public))
    evidence = sorted([*WORK.glob("reviewer-*/*.json"), *WORK.glob("reviewer-*/*.py"),
                       *WORK.glob("reviewer-*/*.csv"), WORK / "adjudicator/ruling.csv",
                       WORK / "initial-commitments.json", WORK / "current-commitments.json"])
    audit = {p.relative_to(WORK).as_posix(): sha(p) for p in evidence}
    immutable(WORK / "review/receipt.json", json.dumps(audit, indent=2, sort_keys=True).encode())
    manifest = dict(schema="i25.exact-reference.1", attribution=ATTRIBUTION,
                    observations="not_collected", local_mapping="unapproved", editions=EDITIONS,
                    inputs={p.name: PINS[p] for p in (OLD, NPU, PATO)},
                    authorities={LAB: "https://cms.ifcc.org/wp-content/uploads/npu-codes-latest.csv",
                                 PATH: "https://www.patobank.dk/wp-content/uploads/2026/12/patoSnoMed_2027-01.xlsx"},
                    rows=len(rows), eligible=sum(r[11] == "display" for r in rows),
                    review_sha256=sha(WORK / "review/receipt.json"), csv_sha256=sha(OUT / "definitions.csv"))
    immutable(OUT / "manifest.json", json.dumps(manifest, indent=2, sort_keys=True).encode())
    print("Release digest", sha(OUT / "manifest.json"), "Counts", counts)
    return rows


if __name__ == "__main__":
    compile_pack()
