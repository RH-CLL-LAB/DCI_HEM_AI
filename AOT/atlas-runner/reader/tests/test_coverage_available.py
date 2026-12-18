"""Invented selected-field availability, partition and disclosure boundaries."""
import unittest

from test_contract import load
from test_coverage_integrity import QUALITY, REGIONS, STATUS, YEARS, availability, labels
from test_interop import coverage
from screened import validate


def recorded(rows, available, kind="text"):
    data = availability(rows, available)
    field = next(r for r in data["field-evidence"] if r["column_name"] == "When")
    field["column_type"] = kind
    return data


def quality_rows(state, available, kind="text"):
    data = recorded(coverage([80], 80), available, kind)
    data[QUALITY][1]["quality_state"] = state
    return data


class CoverageAvailabilityTests(unittest.TestCase):
    def test_region_counts_require_recorded_values(self):
        for available in (0, 80, 155):
            with self.subTest(available=available), self.assertRaisesRegex(
                    ValueError, "^Regional coverage exceeds available records$"):
                load(recorded(coverage([80, 80], region=True), available))
        load(recorded(coverage([80, 80], region=True), 160))

    def test_quality_counts_every_recorded_category(self):
        for state in ("unrecognised", "sentinel", "outside_display_range", "invalid"):
            with self.subTest(state=state), self.assertRaisesRegex(
                    ValueError, "^Date coverage exceeds available records$"):
                load(quality_rows(state, 80))
            load(quality_rows(state, 160))
        load(quality_rows("missing", 80))

    def test_complete_quality_predicates(self):
        with self.assertRaisesRegex(ValueError, "^Inconsistent recorded date quality$"):
            load(quality_rows("missing", 160, "date"))
        matched = load(quality_rows("missing", 80, "timestamp without time zone"))
        self.assertEqual(validate.coverage_availability(matched)["Oak", "When", "date_quality"], "matched")
        # A text profile can count whitespace that the parser classifies as missing.
        bounded = load(quality_rows("missing", 160))
        self.assertEqual(validate.coverage_availability(bounded)["Oak", "When", "date_quality"],
                         "upper_bound_only")

    def test_recorded_complement_at_both_thresholds(self):
        for region, kind in ((True, "integer"), (False, "date")):
            for k in (5, 8):
                for gap in (0, 1, k - 1, k):
                    with self.subTest(region=region, k=k, gap=gap):
                        data = recorded(coverage([60, 60 - gap], region=region), 120, kind)
                        for row in data[REGIONS if region else YEARS]:
                            row["support_k"] = k
                        if 0 < gap < k:
                            with self.assertRaisesRegex(ValueError, "^Unsafe count or complement$"):
                                load(data)
                        else:
                            self.assertFalse(validate.disclosure_review_required(load(data)))

    def test_uncertain_recorded_complement_holds(self):
        for region in (True, False):
            for gap in (0, 1, 4, 5):
                with self.subTest(region=region, gap=gap):
                    tables = load(recorded(coverage([60, 60 - gap], region=region), 120))
                    self.assertEqual(validate.disclosure_review_required(tables), gap in (1, 4))
                    key = "Oak", "When", "region" if region else "year"
                    state = "unresolved" if gap in (1, 4) else "upper_bound_only"
                    self.assertEqual(validate.coverage_availability(tables)[key], state)

    def test_labels_only_bound_available_rows(self):
        for region in (False, True):
            with self.subTest(region=region), self.assertRaisesRegex(ValueError, "exceeds available records"):
                load(recorded(labels(2, region=region), 5))
            # There are at least ten, not exactly ten, records in the two bins.
            self.assertFalse(validate.disclosure_review_required(load(recorded(labels(2, region=region), 11))))

    def test_quality_without_years(self):
        data = quality_rows("sentinel", 80)
        data[YEARS].clear()
        data[STATUS] = [row for row in data[STATUS] if row["dimension"] != "year"]
        with self.assertRaisesRegex(ValueError, "^Date coverage exceeds available records$"):
            load(data)

    def test_quality_is_an_independent_bound_for_years(self):
        # The quality partition uses five as its minimum. The published year
        # partition uses eight, including for its omitted recorded categories.
        data = coverage([55, 60], 115)
        data[QUALITY][1]["n_rows"] = 5
        data[QUALITY].append(dict(data[QUALITY][1], quality_state="missing", n_rows=40))
        for row in data[YEARS]:
            row["support_k"] = 8
        with self.assertRaisesRegex(ValueError, "^Unsafe count or complement$"):
            load(data)

    def test_withheld_field_is_never_zero(self):
        data = load(coverage([80, 80], region=True))
        self.assertEqual(validate.coverage_availability(data)["Oak", "When", "region"], "not_released")
        self.assertFalse(validate.disclosure_review_required(data))


if __name__ == "__main__":
    unittest.main()
