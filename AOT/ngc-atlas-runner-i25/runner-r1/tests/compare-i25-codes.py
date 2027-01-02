"""Independent SQLite check for the manufactured, closed-contract code fixture."""
import csv
import sqlite3
import sys
from pathlib import Path

with Path(sys.argv[1]).open(encoding="utf-8-sig", newline="") as src:
    fixture = list(csv.DictReader(src))
assert len(fixture) == 1000 and all(row["source"] == "FICT-COUNTS" for row in fixture)
with sqlite3.connect(":memory:") as db:
    db.execute("CREATE TABLE example (record TEXT PRIMARY KEY, person TEXT NOT NULL, token TEXT NOT NULL)")
    db.executemany("INSERT INTO example VALUES (?,?,?)",
                   ((r["record_id"],r["person_id"],r["analysiscode"]) for r in fixture))
    actual = list(db.execute("""
       SELECT token, COUNT(DISTINCT record), COUNT(DISTINCT person),
         (SELECT COUNT(*) FROM example), (SELECT COUNT(DISTINCT person) FROM example)
       FROM example GROUP BY token ORDER BY token"""))
    assert actual == [("F02000",600,100,1000,300),("F03000",400,250,1000,300)]
    both, = db.execute("""SELECT COUNT(*) FROM
      (SELECT person FROM example GROUP BY person HAVING COUNT(DISTINCT token)=2)""").fetchone()
    assert both == 50
    for row in actual:
        print(*row, sep=",")
