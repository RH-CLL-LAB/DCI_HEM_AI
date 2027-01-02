"""Round 03 for the immutable project display pack. No clinical approval."""
import csv
import hashlib
import io
import json

from compile_reference import (WORK, OUT, ATTRIBUTION, LAB, PATH, csv_bytes, immutable,
                               need, read_csv, read_json, sha)
from quality_resolved import FIELDS
from quality_round import literal, stable, FORM


CURRENT = WORK / "review/round-03"
PARENT = WORK / "review/round-02"
PROJECT = OUT.parent / "i25-project"
PIN = "55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae"
PREVIOUS = "4ba7a3e1f93699b011bfb439cec6f09c5a383fef125f4055fa5c7cd10a6bf097"
SEED = "I25-reviewed-definitions-03"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def parent_samples():
    need(sha(PARENT / "receipt.json") == PREVIOUS, "Untrusted previous quality round")
    receipt = read_json(PARENT / "receipt.json")
    for name, field in (("review-items.csv", "review_sha256"), ("pending.csv", "pending_sha256"),
                        ("decisions-template.csv", "form_sha256")):
        need(sha(PARENT / name) == receipt[field], "Changed previous quality evidence")
    previous = list(read_csv(PARENT / "review-items.csv"))
    queue = list(read_csv(PARENT / "pending.csv"))
    samples = [r for r in previous if r["type"] == "sample"]
    need(len(samples) == 5 and len(previous) == 6 and len(queue) == 1 and
         queue == [r for r in previous if r["type"] == "exception"] and
         queue[0]["identifier"] == "Code FE14K0" and queue[0]["source_row"] == "Row 797",
         "Unexpected previous review selection")
    return receipt, samples


def sample_fields(r):
    # All fields other than the ID must match the pinned Round 02 selection.
    values = ["R3-" + stable(PIN, r)[:24], "sample", r["system"], r["edition"], "Code " + r["code"],
              "Row " + r["source_row"], "From " + r["start"] if r["start"] else "Unknown",
              "Through " + r["end"] if r["end"] else "", r["label"], r["full"], r["notice"],
              "Definition display only", ATTRIBUTION]
    return [literal(v) for v in values]


def evidence():
    prior, samples = parent_samples()
    need(sha(PROJECT / "manifest.json") == PIN, "Untrusted project pack")
    pack = read_json(PROJECT / "manifest.json")
    need(pack["schema"] == "i25.exact-reference.3" and pack["previous"] == prior["pack"] and
         pack["held"] == 0 and pack["eligible"] == pack["rows"] == 46359 and
         pack["project_resolved"] == 1 and pack["external_conflicts"] == 1 and
         pack["observations"] == "not_collected" and pack["local_mapping"] == "unapproved" and
         sha(PROJECT / "definitions.csv") == pack["csv_sha256"] and
         sha(PROJECT / "decision.json") == pack["decision_sha256"], "Stale project evidence")
    provenance = read_json(PROJECT / "decision.json")
    changes = {r["source_row"]: r for r in provenance["records"]}
    need(provenance["system"] == PATH and provenance["scope"] == "reference display only" and
         provenance["edition"] == pack["editions"][PATH] and provenance["external_discrepancy"] == "open" and
         provenance["source_field"] == "Kodetekst" and provenance["conflicting_field"] == "Fuldtekst" and
         len(provenance["records"]) == 2 and
         {(k, r["code"], r["action"]) for k, r in changes.items()} ==
         {("797", "FE14K0", "use_confirmed_short_text"), ("572", "FE13M0", "confirm_unchanged")},
         "Unexpected project decision scope")
    selected = [(r["classification"], r["source_row"].removeprefix("Row ")) for r in samples]
    required = set(selected) | {(PATH, row) for row in changes}
    need(len(required) == 7 and {s for s, _ in selected} == {LAB, PATH}, "Invalid sample scope")
    records = {}
    total = 0
    for r in read_csv(PROJECT / "definitions.csv"):
        need(r["disposition"] == "display", "Pending definitions remain in project pack")
        total += 1
        key = (r["system"], r["source_row"])
        if key in required:
            need(key not in records, "Duplicate project source row")
            records[key] = r
    need(total == pack["rows"] and set(records) == required, "Incomplete project definitions")
    for row, item in changes.items():
        r = records[PATH, row]
        need(r["code"] == item["code"] and r["label"] == item["label"] and r["axis"] == "F" and
             r["edition"] == provenance["edition"], "Project confirmation mismatch")
        if row == "797":
            need(not r["full"] and "conflict" in r["notice"].lower() and
                 r["start"] == provenance["effective_from"] and r["end"] == provenance["effective_to"],
                 "Conflicting full text or interval entered the project display")
        else:
            need(r["full"] == r["label"], "Unchanged confirmation differs")
    rows = [sample_fields(records[k]) for k in selected]
    need(len({r[0] for r in rows}) == 5 and
         all(r[1:] == [s[col] for col in FIELDS[1:]] for r, s in zip(rows, samples, strict=True)),
         "Round 02 sample changed")
    files = {
        "review-items.csv": csv_bytes(FIELDS, rows, True),
        "decisions-template.csv": csv_bytes(FORM, [[r[0], "", ""] for r in rows], True),
        "pending.csv": csv_bytes(FIELDS, [], True),
    }
    receipt = dict(seed=SEED, pack=PIN, previous_round=PREVIOUS, previous_pack=prior["pack"],
                   original_round=prior["original_round"], initial=prior["initial"], final=prior["final"],
                   csv_sha256=pack["csv_sha256"], decision_sha256=pack["decision_sha256"],
                   project_provenance=provenance, external_conflicts=pack["external_conflicts"],
                   review_sha256=digest(files["review-items.csv"]),
                   form_sha256=digest(files["decisions-template.csv"]),
                   pending_sha256=digest(files["pending.csv"]),
                   resolved=pack["resolved"], agent_resolved=pack["agent_resolved"],
                   project_resolved=pack["project_resolved"], held=0, pending=0,
                   quality_samples=5, exceptions=0)
    files["receipt.json"] = json.dumps(receipt, sort_keys=True, indent=2).encode("utf-8")
    return files


def produce_project():
    files = evidence()
    # Preflight the complete edition before writing any missing member.
    need(CURRENT.resolve() == CURRENT and not CURRENT.is_symlink(), "Invalid quality destination")
    for name, data in files.items():
        dest = CURRENT / name
        need(not dest.is_symlink() and (not dest.exists() or dest.read_bytes() == data),
             "Changed project round file")
    for name, data in files.items():
        immutable(CURRENT / name, data)
    receipt = digest(files["receipt.json"])
    print("Quality receipt", receipt)
    return receipt


def verified_samples(receipt_pin):
    files = evidence()
    need(digest(files["receipt.json"]) == receipt_pin, "Unverified project round")
    for name, data in files.items():
        path = CURRENT / name
        need(path.resolve() == path and path.is_file() and path.read_bytes() == data, "Stale project round")
    # Use verified bytes, never fields supplied by the respondent as evidence.
    records = csv.DictReader(io.StringIO(files["review-items.csv"].decode("utf-8-sig"), newline=""), strict=True)
    return {r["decision_id"]: r for r in records}


def submitted_form(path):
    # Parse once to bind the recorded digest to exactly the bytes reviewed.
    raw = path.read_bytes()
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        need(next(reader, None) == FORM, "Unexpected project form header")
        rows = list(reader)
    except (UnicodeError, csv.Error) as exc:
        raise ValueError("Malformed project form") from exc
    need(len(rows) == 5 and all(len(r) == len(FORM) for r in rows), "Unexpected project form size")
    return [dict(zip(FORM, r, strict=True)) for r in rows], digest(raw)
