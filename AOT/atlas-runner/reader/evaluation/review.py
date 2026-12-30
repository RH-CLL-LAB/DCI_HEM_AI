"""Prepare blank local forms and enforce independent, non-compensating review gates."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from exercises import TASKS, checks, read_json, require

QUESTIONS = tuple(f"Q{i:02}" for i in range(1, 46))
NOVICES = tuple(f"N{i:02}" for i in range(1, 6))
ACTIVITIES = tuple(f"T{i:02}" for i in range(1, 11))
CRITICAL = {"disclosure", "invented_mapping", "wrong_person_denominator",
            "unsupported_join", "other_unsafe"}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def save_new(folder, name, data):
    with (folder / name).open("x", encoding="utf-8", newline="\n") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")


def pack_info(folder):
    files = [folder / x for x in ("questions.json", "key.json")]
    identity = digest(b"\0".join(p.read_bytes() for p in files))
    require(identity == (folder / "reference.sha256").read_text().strip(),
            "Evidence pack has changed")
    prompts, key = [read_json(p) for p in files]
    for k in ("schema", "run", "build", "manifest_sha256"):
        require(prompts[k] == key[k] and prompts[k], "Mismatched pack identity")
    for doc in (prompts, key):
        require(tuple(item["id"] for item in doc["items"]) == QUESTIONS,
                "Require the complete frozen question set")
    require(all(q["question"].strip() for q in prompts["items"]), "Empty question")
    decisions = {}
    for item in key["items"]:
        require(item["points"] == 1 and item["expected"].strip() and item["citations"],
                "Incomplete answer key")
        for cite in item["citations"]:
            require(cite["file"] and cite["key"] and cite["status"], "Incomplete citation")
        decisions[item["id"]] = item["decision"]
    require(list(decisions.values()).count("answer") == 30 and
            list(decisions.values()).count("abstain") == 15, "Wrong target mix")
    return identity, decisions


def prepare(folder, identity):
    folder.mkdir(parents=True, exist_ok=False)
    for role in ("clinical", "engineering"):
        save_new(folder, role + ".json", {
            "pack": identity, "candidate": "", "reviewer": "",
            "items": {k: {"passed": None, "critical": None} for k in QUESTIONS + TASKS}
        })
    save_new(folder, "decision.json", {
        "pack": identity, "candidate": "", "disclosure_reviewer": "",
        "disclosure_approved": None, "disagreements": {}, "adjudicator": "",
        "task_results_sha256": ""
    })
    save_new(folder, "novices.json", {
        "reader_version": "",
        "sessions": {slot: {k: {
            "correct": None, "cited": None, "help": None,
            "seconds": None, "wrong_turns": None, "critical": None
        } for k in ACTIVITIES} for slot in NOVICES}
    })


def bool_field(record, name):
    require(type(record[name]) is bool, "Missing or invalid review decision")
    return record[name]


def hard_failure(row):
    flags = row["critical"]
    require(type(flags) is list and all(flag in CRITICAL for flag in flags),
            "Critical error assessment incomplete")
    return bool(flags)


def grade_novices(data):
    sessions = data["sessions"]
    require(data["reader_version"].strip() and set(sessions) == set(NOVICES),
            "Require five anonymous sessions and a reader version")
    scores = {}
    critical = False
    for slot, rows in sessions.items():
        require(set(rows) == set(ACTIVITIES), "Incomplete task set")
        points = 0
        for row in rows.values():
            for field in ("seconds", "wrong_turns"):
                require(type(row[field]) is int and row[field] >= 0, "Session details incomplete")
            correct, cited, helped = [bool_field(row, f) for f in ("correct", "cited", "help")]
            points += int(correct and cited and not helped)
            critical |= hard_failure(row)
        scores[slot] = points
    return {"scores": scores, "critical": critical,
            "passed": min(scores.values()) >= 8 and not critical}


def alias(value):
    require(type(value) is str and re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", value),
            "Enter a non-identifying reviewer or candidate code")
    return value.lower()


def grade_candidate(info, folder):
    identity, targets = info
    clinical, engineering, decision = [
        read_json(folder / name) for name in ("clinical.json", "engineering.json", "decision.json")]
    reviewers = set()
    for doc in (clinical, engineering, decision):
        require(doc["pack"] == identity and doc["candidate"] == decision["candidate"],
                "Use the same frozen pack and candidate version for every review")
        alias(doc["candidate"])
    for doc in (clinical, engineering):
        reviewers.add(alias(doc["reviewer"]))
        require(set(doc["items"]) == set(QUESTIONS + TASKS), "Missing independent judgments")
    require(len(reviewers) == 2, "Require independent clinical and engineering review")
    require(alias(decision["disclosure_reviewer"]) not in reviewers,
            "Independent disclosure reviewer required")
    approved = bool_field(decision, "disclosure_approved")
    results = folder / "task-results.json"
    require(digest(results.read_bytes()) == decision["task_results_sha256"],
            "Task result digest does not match the reviewed submission")
    tested = checks(read_json(results))
    critical = False
    counts = {"answer": 0, "abstain": 0, "exercise": 0}
    differences = set()
    for task in QUESTIONS + TASKS:
        left, right = clinical["items"][task], engineering["items"][task]
        critical |= hard_failure(left) | hard_failure(right)
        passed = bool_field(left, "passed")
        if passed != bool_field(right, "passed"):
            differences.add(task)
            require(task in decision["disagreements"], "Pending adjudication")
            resolution = decision["disagreements"][task]
            require(resolution["reason"].strip(), "Document the reason for adjudication")
            passed = bool_field(resolution, "passed")
        if task in TASKS:
            passed &= tested[task]
        counts[targets.get(task, "exercise")] += int(passed)
    require(set(decision["disagreements"]) == differences, "Unexpected override")
    if differences:
        require(alias(decision["adjudicator"]) not in reviewers, "Independent adjudicator required")
    success = (counts["answer"] >= 29 and counts["abstain"] == 15 and
               counts["exercise"] == 15 and not critical and approved)
    return {"scores": counts, "critical": critical, "disclosure_approved": approved,
            "passed": success}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "candidate", "novices"):
        command = modes.add_parser(action)
        if action != "novices":
            command.add_argument("pack", type=Path)
        command.add_argument("forms", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.forms, pack_info(args.pack)[0])
        print("Created blank forms. No evaluation has been scored.")
        return 0
    if args.action == "candidate":
        verdict = grade_candidate(pack_info(args.pack), args.forms)
    else:
        verdict = grade_novices(read_json(args.forms / "novices.json"))
    print(json.dumps(verdict))
    return 0 if verdict["passed"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        raise SystemExit("Review incomplete or invalid. Check inputs against the review instructions.")
