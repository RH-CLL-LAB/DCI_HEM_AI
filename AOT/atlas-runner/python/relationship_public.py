"""Screen an archived distinct-key partition against its current local policy."""
import csv
import hashlib
import json
import re
from pathlib import Path


CELLS = ("left_one", "left_repeated", "right_one", "right_repeated", "both_one",
         "left_repeated_match", "right_repeated_match", "both_repeated")
HEADER = ("run_id", "pair_id", "policy_hash", "minimum_cell_count", "status", *CELLS)
TERMINAL = {"needs_review", "requires_bridge", "source_unavailable", "binding_mismatch",
            "incomplete_keys", "query_failed", "budget_skipped", "invalid_evidence"}


def outcome(pair_id, status, cardinality=None, left=None, right=None, matched=None):
    return dict(pair_id=pair_id, status=status, cardinality=cardinality, left_people=left,
                right_people=right, matched_people=matched)


def release(pair_id, row, threshold):
    if row["status"] in TERMINAL and all(row[name] == "" for name in CELLS):
        return outcome(pair_id, row["status"])
    numbers = [row[name] for name in (*CELLS, "minimum_cell_count")]
    if (row["status"] != "complete" or
            not all(isinstance(s, str) and re.fullmatch(r"0|[1-9][0-9]{0,15}", s) for s in numbers)):
        return outcome(pair_id, "invalid_evidence")
    archived = int(row["minimum_cell_count"])
    if archived < 5 or type(threshold) is not int or threshold < 5:
        return outcome(pair_id, "invalid_evidence")
    cells = {key: int(row[key]) for key in CELLS}
    if sum(cells.values()) > 2**53-1:
        return outcome(pair_id, "invalid_evidence")
    if any(0 < value < max(threshold, archived) for value in cells.values()):
        return outcome(pair_id, "withheld_privacy")
    matched = sum(cells[key] for key in CELLS[4:])
    left = matched + cells["left_one"] + cells["left_repeated"]
    right = matched + cells["right_one"] + cells["right_repeated"]
    if not min(left, right):
        return outcome(pair_id, "empty_source")
    if not matched:
        label = "no_matches"
    elif cells["both_repeated"]:
        label = "many_to_many"
    elif cells["left_repeated_match"] and cells["right_repeated_match"]:
        label = "mixed_direction"
    elif cells["left_repeated_match"]:
        label = "many_to_one"
    elif cells["right_repeated_match"]:
        label = "one_to_many"
    else:
        label = "one_to_one"
    return outcome(pair_id, "published", label, left, right, matched)


def relationship_public(project_root, run_dir, run_id, k):
    params = Path(project_root) / "config"
    doc = params / "resource-relationships.json"
    if not doc.is_file():
        return []
    map_bytes = doc.read_bytes()
    binding_bytes = (params / "relationship-bindings.json").read_bytes()
    config, binding_doc = json.loads(map_bytes), json.loads(binding_bytes)
    pairs = config["pairs"]
    resources = [r["id"] for r in config["resources"]]
    bound = {p["id"]: p for p in binding_doc["pairs"]}
    ids = {p["id"] for p in pairs}
    if (config["version"] != 1 or binding_doc["version"] != 1 or len(ids) != len(pairs)
            or len(resources) != len(set(resources)) or len(bound) != len(binding_doc["pairs"])
            or not bound.keys() <= ids or any(
                p["left"] not in resources or p["right"] not in resources or p["left"] == p["right"]
                or p["route_status"] not in {"reviewed_same_database", "requires_bridge", "needs_review"}
                for p in pairs)):
        raise ValueError("Invalid relationship resource configuration")
    sources = {r["id"]: r["sources"] for r in config["resources"]}
    pair_by_id = {p["id"]: p for p in pairs}
    for key, binding in bound.items():
        for side in ("left", "right"):
            spec = binding[side]
            if (set(spec) != {"source","database","schema","table","key","type"} or
                    any(not isinstance(s,str) or not s for s in spec.values()) or
                    spec["source"] not in sources[pair_by_id[key][side]]):
                raise ValueError("Invalid relationship source binding")
    fingerprint = ".".join(hashlib.sha256(blob).hexdigest() for blob in (map_bytes, binding_bytes))
    path = None
    if run_dir:
        root = Path(run_dir).resolve()
        path = (root / "logs" / "relationship_evidence.csv").resolve()
        if not path.is_relative_to(root):
            raise ValueError("Relationship receipt outside selected run")
    valid, stored = False, {}
    if path and path.is_file() and path.stat().st_size <= 1048576:
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, strict=True)
                rows = list(reader)
                valid = bool(isinstance(run_id,str) and run_id and type(k) is int and k>=5) and tuple(reader.fieldnames or ()) == HEADER and all(
                    None not in row and None not in row.values() and row["run_id"] == run_id
                    and row["policy_hash"] == fingerprint and row["pair_id"] in ids for row in rows)
                stored = {r["pair_id"]: r for r in rows} if valid else {}
                valid = valid and len(stored) == len(rows)
        except (OSError, UnicodeError, csv.Error):
            valid = False
    result = []
    for pair in pairs:
        key = pair["id"]
        if pair["route_status"] == "requires_bridge":
            state = "requires_bridge"
        elif pair["route_status"] != "reviewed_same_database" or bound.get(key, {}).get("reviewed") is not True:
            state = "needs_review"
        elif not path or not path.exists():
            state = "not_collected"
        elif not valid:
            state = "invalid_evidence"
        elif key not in stored:
            state = "not_collected"
        else:
            result.append(release(key, stored[key], k))
            continue
        result.append(outcome(key, state))
    return result
