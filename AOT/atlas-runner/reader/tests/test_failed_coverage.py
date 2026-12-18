"""Fictional v1 failure outcomes from CSV to cited status without observations."""
import csv
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_build import build, package, sample
from test_contract import Lookup, VERSION, key_for, load
from test_coverage_integrity import STATUS, YEARS, labels
from test_coverage_receipts import receipt
from test_interop import coverage
from test_owners import browser
from test_pair_support import lookup


def empty(state, operation=None):
    rows = coverage([])
    rows[STATUS][0].update(collection_status=state, release_status=state)
    return rows if operation is None else receipt(rows, operation)


class FailedCoverageTests(unittest.TestCase):
    def test_terminal_state_only(self):
        for state in ("query_failed", "budget_skipped"):
            for dimension in ("year", "date_quality", "date_format", "region"):
                rows = empty(state)
                rows[STATUS][0]["dimension"] = dimension
                with self.subTest(state=state, dimension=dimension):
                    try:
                        t = load(rows)
                    except ValueError as exc:
                        self.fail(f"Valid status-only assessment rejected: {exc}")
                    self.assertFalse(t[YEARS])
                    result = lookup(t).resolve(STATUS, key_for(STATUS, t[STATUS][0]), "collection_status", **VERSION)
                    self.assertEqual(result["value"], state)
                    self.assertEqual(result["states"]["release_status"], state)
                    self.assertEqual(result["context"]["operation_status"], "not_bound")
                    self.assertEqual(result["reference"]["file"], "downloads/atlas_coverage_status.csv")

    def test_incompatible_receipts_and_unknown_states(self):
        for state, op in (("invented", None), ("query_failed", "published"),
                          ("query_failed", "budget_skipped"), ("budget_skipped", "failed")):
            with self.subTest(state=state, operation=op), self.assertRaises(ValueError):
                load(empty(state, op))
        for rows in (labels(2), coverage([160]), coverage([160], region=True)):
            for state in ("query_failed", "budget_skipped"):
                rows[STATUS][0].update(collection_status=state, release_status=state)
                with self.assertRaisesRegex(ValueError, "Conflicting coverage release"):
                    load(rows)
        rows = empty("budget_skipped")
        rows[STATUS][0]["collection_status"] = "query_failed"
        with self.assertRaisesRegex(ValueError, "Invalid coverage state"):
            load(rows)

    def test_no_partial_output(self):
        for review in (False, True):
            with tempfile.TemporaryDirectory() as work:
                args = sample(Path(work)/"sample", empty("query_failed", "published"))
                with self.assertRaisesRegex(ValueError, "Conflicting coverage operation"):
                    build.build(**args, review_only=review)
                self.assertFalse(args["output"].exists())

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
    def test_r_csv_to_reader(self):
        path = Path(__file__).with_name("coverage_fixture.R")
        proc = subprocess.run([os.environ.get("RSCRIPT", "Rscript"), "--vanilla", str(path)],
                              check=True, capture_output=True, timeout=90)
        examples = list(csv.DictReader(StringIO(proc.stdout.decode("utf-8"))))
        self.assertEqual([x["release_status"] for x in examples], ["query_failed", "budget_skipped"])
        for row in examples:
            state, operation = row["release_status"], row.pop("operation")
            rows = empty(state, operation)
            rows[STATUS][0].update(row)
            t = load(rows)
            key = key_for(STATUS, t[STATUS][0])
            self.assertEqual(Lookup(t).resolve(STATUS, key, "release_status", **VERSION)["decision"], "abstain")
            reviewer = lookup(t)
            cited = reviewer.resolve(STATUS, key, "release_status", **VERSION)
            self.assertEqual(cited["value"], state)
            self.assertEqual(cited["reference"]["key"], key)
            self.assertEqual(cited["context"]["operation_status"], operation)
            missing = reviewer.resolve(YEARS, dict(table_name="Oak", date_column="When", year="2012"),
                                       "n_rows", **VERSION)
            self.assertEqual(missing["decision"], "abstain")
            self.assertNotIn("value", missing)
            with tempfile.TemporaryDirectory() as work:
                args = sample(Path(work)/"fixture",rows)
                pin = build.build(**args, review_only=True)
                site = args["output"]
                package.verify_tree(site,pin=pin)
                meta = json.loads((site/"catalogue.json").read_bytes())["tables"]
                self.assertEqual(meta[YEARS]["rows"],0)
                self.assertIn(state,meta[STATUS]["allowed_states"]["collection_status"])
                page = browser(site,"time?source=Oak")
                self.assertIn('data-time-layer="primary" data-status="' + state + '"',page)
                self.assertIn("No primary year count is available",page)
                self.assertIn("atlas_coverage_status.csv",page)
                self.assertNotIn("0 records", page.split("Primary year evidence")[-1].split("Regional evidence")[0])


if __name__ == "__main__":
    unittest.main()
