"""Run the DBI stub tests and execute generated grouped SQL on fictional tiles."""
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile


def main():
    engine = Path(__file__).resolve().parents[1]
    rscript = os.environ.get("RSCRIPT") or shutil.which("Rscript")
    if not rscript:
        raise SystemExit("Install Rscript or set RSCRIPT to its executable.")
    with tempfile.TemporaryDirectory() as work:
        output = Path(work) / "probe.sql"
        subprocess.run(
            [rscript, "--vanilla", "tests/test-portable-probes.R", str(output)],
            cwd=engine, check=True,
        )
        query = output.read_text(encoding="utf-8")
    database = sqlite3.connect(":memory:")
    try:
        database.execute("CREATE TABLE canvas (tile TEXT, shade TEXT)")
        records = [
            ("1", "green"), ("01", "green"), ("Ab", "green"), ("ab", "green"),
            ("9007199254740992", "green"), ("9007199254740993", "green"),
            ("repeat", "green"), ("repeat", "green"), ("unfilled", "un'known"),
            ("absent", None), ("blank", "\t "), ("invalid", "unknown"),
            ("mix", "green"), ("mix", "blue"),
        ]
        database.executemany("INSERT INTO canvas VALUES (?, ?)", records)
        expected = [("conflicting", "", 1), ("invalid", "", 1),
                    ("missing", "", 3), ("valid", "green", 7)]
        if database.execute(query).fetchall() != expected:
            raise AssertionError("Grouped query lost an exact spelling or repeated a key")
        database.executemany("INSERT INTO canvas VALUES (?, ?)", [(None, "green"), (" ", "green")])
        if ("key_missing", "", 2) not in database.execute(query).fetchall():
            raise AssertionError("Blank and null keys must be flagged")
    finally:
        database.close()
    print("PASS grouped SQL, exact key spellings, repeats, conflicts and missing sentinels")


if __name__ == "__main__":
    main()
