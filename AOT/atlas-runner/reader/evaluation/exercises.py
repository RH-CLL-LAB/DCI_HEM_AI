"""Check reviewed reference solutions or compare precomputed results. Never run submissions."""

import argparse
import json
from pathlib import Path
import re
import sqlite3
import subprocess

HERE = Path(__file__).resolve().parent
TASKS = tuple(f"S{i:02}" for i in range(1, 16))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(path):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "Duplicate JSON key")
        return obj

    def reject_number(_):
        raise ValueError("Invalid number")

    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=reject_number)


def reference(rscript="Rscript"):
    # Only the trusted reference files bundled with this software are executable.
    sql = (HERE / "reference.sql").read_text(encoding="utf-8")
    chunks = re.split(r"^-- (S\d\d)\n", sql, flags=re.MULTILINE)
    require(not chunks[0] and tuple(chunks[1::2]) == TASKS[:8], "Unexpected SQL reference")
    out = {}
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript((HERE / "fictional.sql").read_text(encoding="utf-8"))
        connection.execute("PRAGMA query_only=ON")
        for task, statement in zip(chunks[1::2], chunks[2::2]):
            out[task] = [list(row) for row in connection.execute(statement)]
    finally:
        connection.close()

    driver = r'''
emit <- function(id, values) {
  stopifnot(length(values)>0, !anyNA(values))
  cat(paste(c(id,as.character(values)),collapse="\t"),"\n",sep="")
}
source("fictional.R", encoding="UTF-8")
source("reference.R", encoding="UTF-8")
'''
    result = subprocess.run([rscript, "--vanilla", "-"], cwd=HERE, input=driver,
                            encoding="utf-8", capture_output=True, timeout=30, check=True)
    for line in result.stdout.splitlines():
        task, *row = line.split("\t")
        require(task in TASKS[8:] and task not in out, "Unexpected R reference")
        out[task] = [[int(v) if v.isdigit() else v for v in row]]
    return out


def checks(actual):
    expected = read_json(HERE / "expected.json")
    prompts = read_json(HERE / "exercises.json")
    require(tuple(item["id"] for item in prompts) == TASKS, "Incomplete exercise prompts")
    require(type(actual) is dict and set(actual) == set(expected) == set(TASKS),
            "Require one output for every exercise")
    # JSON equality distinguishes true from 1, missing cells from zero and text from numbers.
    return {key: json.dumps(actual[key], allow_nan=False) ==
            json.dumps(expected[key], allow_nan=False) for key in TASKS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--reference", action="store_true")
    mode.add_argument("--results", type=Path)
    parser.add_argument("--rscript", default="Rscript")
    args = parser.parse_args()
    passed = checks(reference(args.rscript) if args.reference else read_json(args.results))
    print("Bundled reference check" if args.reference else "Submitted output check",
          f"{sum(passed.values())}/{len(passed)}")
    if not all(passed.values()):
        print("Review", ", ".join(k for k, ok in passed.items() if not ok))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
