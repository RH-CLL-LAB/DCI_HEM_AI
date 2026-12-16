"""Fictional package round trips across the release, projection and retrieval boundary."""
import json
from pathlib import Path
import tempfile
import unittest

from test_build import build, package, sample
from test_contract import Lookup, ReviewContext, VERSION, key_for
from test_coverage_integrity import QUALITY, REGIONS, YEARS, labels
from test_interop import band, coverage


class PipelineContractTests(unittest.TestCase):
    def verify_projection(self, rows, fields, held=False):
        with tempfile.TemporaryDirectory() as work:
            args = sample(Path(work)/"input", rows)
            pin = build.build(**args, review_only=True)
            site = args["output"]
            manifest = package.verify_tree(site, pin=pin)
            catalog = json.loads((site/"catalogue.json").read_bytes())
            self.assertEqual(catalog["decision"], manifest["decision"])
            self.assertIs(manifest["disclosure_hold"], held)
            self.assertTrue(manifest["review_only"])
            self.assertFalse(catalog["use"]["study_join_authorised"])
            self.assertEqual(catalog["use"]["default_retrieval"], "abstain")
            self.assertFalse((site/"downloads").exists())
            tables = build._read_inputs(args["archive"], args["input_sha256"],
                                        json.loads(args["settings"].read_bytes()), Path(work)/"read")
            decision = manifest["decision"]
            ordinary = Lookup(tables, decision=decision)
            context = ReviewContext.for_private_review(decision, purpose="verification")
            reviewer = Lookup(tables, decision=decision, review_context=context)
            for table, field in fields:
                self.assertTrue(tables[table])
                self.assertEqual(catalog["tables"][table]["rows"], len(tables[table]))
                for row in tables[table]:
                    query = table, key_for(table, row), field
                    denied = ordinary.resolve(*query, **VERSION)
                    self.assertEqual(denied["decision"], "abstain")
                    self.assertNotIn("value", denied)
                    reviewed = reviewer.resolve(*query, **VERSION)
                    if row[field] == "":
                        self.assertEqual(reviewed["decision"], "abstain")
                        self.assertNotIn("value", reviewed)
                    else:
                        self.assertEqual(reviewed["decision"], "resolved", query)
                        self.assertEqual(reviewed["value"], row[field])
                        self.assertFalse(reviewed["study_join_authorised"])

    def test_selected_partitions_and_labels(self):
        for region in (True, False):
            fields = [(REGIONS if region else YEARS, "n_rows")]
            self.verify_projection(labels(2, region=region), fields)
            if not region:
                fields.append((QUALITY, "n_rows"))
            self.verify_projection(coverage([70,75], None if region else 145, region), fields)

    def test_held_and_supported_owners(self):
        for records, held in ((17, True), (18, False)):
            self.verify_projection(band("2_to_4", records, 6), [
                ("test-coverage", "person_count"), ("aggregate-products", "record_count"),
                ("source-populations", "people"), ("source-evidence", "n_rows"),
                ("field-evidence", "n_missing")], held=held)


if __name__ == "__main__":
    unittest.main()
