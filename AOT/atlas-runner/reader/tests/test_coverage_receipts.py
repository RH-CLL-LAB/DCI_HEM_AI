"""Invented selected-year operations and coverage outcomes."""
from pathlib import Path
import tempfile
import unittest

from test_build import build, sample
from test_contract import decision_for, load, Lookup
from test_interop import coverage
from test_coverage_integrity import labels, STATUS


def receipt(rows, status, *, field="When", dimension="year"):
    ops = rows["measurement-operations"]
    ops.append(dict(ops[0], dimension=dimension, value_column="", date_column=field, status=status))
    return rows


class CoverageReceiptTests(unittest.TestCase):
    def test_conflicting_operations_stop_before_projection(self):
        for state in ("failed", "budget_skipped", "no_usable_values", "withheld_privacy", "inapplicable"):
            for review in (False, True):
                with self.subTest(state=state, review=review), tempfile.TemporaryDirectory() as work:
                    args = sample(Path(work)/"fixture", receipt(coverage([80,80]), state))
                    with self.assertRaisesRegex(ValueError, "Conflicting coverage operation"):
                        build.build(**args, review_only=review)
                    self.assertFalse(args["output"].exists())

    def test_no_usable_years_is_not_a_failed_collection(self):
        load(receipt(coverage([],0), "no_usable_values"))
        load(receipt(coverage([80,80]), "published"))
        load(receipt(labels(2), "withheld_privacy"))
        with self.assertRaisesRegex(ValueError, "Conflicting coverage operation"):
            load(receipt(labels(2), "published"))

    def test_only_exact_selected_coverage_is_comparable(self):
        rows = coverage([80,80])
        other = rows["measurement-operations"][0]["value_column"]
        load(receipt(rows, "failed", field=other))
        load(receipt(coverage([80,80]), "failed", dimension="date_agreement"))
        load(coverage([80,80]))  # No corresponding historical operation.
        data = coverage([], None)
        data[STATUS][0].update(release_status="withheld_privacy")
        load(receipt(data, "withheld_privacy"))
        with self.assertRaisesRegex(ValueError, "Conflicting coverage operation"):
            load(receipt(rows=coverage([80,80],160), status="failed", dimension="date_quality"))

    def test_scoped_citations_and_comparison_limits(self):
        from test_contract import VERSION, key_for
        from test_pair_support import lookup
        from test_coverage_available import recorded
        for kind, expected in (("text", "upper_bound_only"), ("date", "matched")):
            rows = recorded(receipt(coverage([75, 75]), "published"), 160, kind)
            t = load(rows)
            reviewer = lookup(t)
            for table, field in ((STATUS, "release_status"), ("atlas_temporal_coverage_years", "n_rows")):
                result = reviewer.resolve(table, key_for(table, t[table][0]), field, **VERSION)
                self.assertEqual(result["context"]["availability_comparison"], expected)
                self.assertEqual(result["context"]["operation_status"], "published")
                self.assertEqual(result["operation"]["key"], key_for("measurement-operations",
                                                                     t["measurement-operations"][-1]))
                self.assertFalse(result["study_join_authorised"])
        t = load(coverage([75, 75]))
        result = lookup(t).resolve(STATUS, key_for(STATUS, t[STATUS][0]), "release_status", **VERSION)
        self.assertNotIn("operation", result)
        self.assertEqual(result["context"]["operation_status"], "not_bound")

    def test_lookup_rechecks_after_receipt_mutation(self):
        t = load(receipt(coverage([80,80]), "published"))
        stale = decision_for(t, approved=True)
        t["measurement-operations"][-1]["status"] = "failed"
        from test_contract import VERSION, key_for
        denied = Lookup(t, decision=stale, expected_decision_sha256=stale["decision_sha256"])
        result = denied.resolve(STATUS, key_for(STATUS, t[STATUS][0]), "release_status", **VERSION)
        self.assertEqual(result["decision"], "abstain")
        self.assertNotIn("value", result)
        self.assertIsNone(result["reference"])
        with self.assertRaises(ValueError):
            _ = denied.rows
        with self.assertRaisesRegex(ValueError, "Conflicting coverage operation"):
            Lookup(t, decision=decision_for(t, review_only=True))


if __name__ == "__main__":
    unittest.main()
