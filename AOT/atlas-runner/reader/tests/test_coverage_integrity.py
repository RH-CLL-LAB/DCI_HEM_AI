"""Synthetic v1 coverage checks. Never treat a withheld count as zero."""
from pathlib import Path
import tempfile
import unittest

from test_build import build, sample
from test_contract import load
from test_interop import coverage


STATUS = "atlas_coverage_status"
YEARS = "atlas_temporal_coverage_years"
QUALITY = "atlas_date_quality_counts"
REGIONS = "atlas_spatial_region_counts"


def labels(number, *, quality=None, region=False, support=5):
    rows = coverage([160], quality, region=region)
    rows[STATUS][0]["release_status"] = "partial_labels_counts_withheld"
    table, label, basis = ((REGIONS, "region_code", "count_basis") if region
                           else (YEARS, "year", "coverage_basis"))
    item = rows[table][0]
    item.update(partition_complete="false", count_privacy_status="withheld_partition_counts",
                n_rows="", pct_rows="", support_k=support)
    item[basis] = "person_supported_label_only"
    rows[table] = [dict(item, **{label: str(2000 + i)}) for i in range(number)]
    return rows


def availability(rows, available):
    selected = next(row for row in rows["field-evidence"] if row["column_name"] == "When")
    selected.update(availability_privacy_status="screened_counts", n_available=available,
                    n_missing=160 - available, pct_available=100 * available / 160,
                    pct_missing=100 * (160 - available) / 160)
    rows["atlas_temporal_coverage"][0]["pct_available"] = selected["pct_available"]
    return rows


class CoverageIntegrityTests(unittest.TestCase):
    def test_collection_status_cannot_disable_reconciliation(self):
        for ix, state in ((0, "query_failed"), (1, "budget_skipped")):
            data = coverage([80, 80], 100)
            data[STATUS][ix]["collection_status"] = state
            for review in (False, True):
                with self.subTest(state=state, review=review), tempfile.TemporaryDirectory() as work:
                    args = sample(Path(work) / "fixture", data)
                    with self.assertRaisesRegex(ValueError, "^Invalid coverage state$"):
                        build.build(**args, review_only=review)
                    self.assertFalse(args["output"].exists())

    def test_failed_or_absent_jobs_never_supply_rows(self):
        for region in (False, True):
            for data in (labels(1, region=region), coverage([160], region=region)):
                for state in ("", "query_failed", "no_approved_key", "absent"):
                    data[STATUS][0]["collection_status"] = state
                    with self.subTest(region=region, state=state), self.assertRaisesRegex(
                            ValueError, "^Invalid coverage state$"):
                        load(data)
                data[STATUS][0]["release_status"] = "absent"
                with self.assertRaisesRegex(ValueError, "^Conflicting coverage release$"):
                    load(data)

    def test_unmeasured_states_do_not_imply_empty_partitions(self):
        for state in ("absent", "inapplicable", "reference_records", "needs_semantics",
                      "no_approved_key", "missing_person_key", "withheld_privacy"):
            data = coverage([], 120)
            collection = "complete" if state in ("missing_person_key", "withheld_privacy") else state
            data[STATUS][0].update(collection_status=collection, release_status=state)
            with self.subTest(state=state):
                load(data)

    def test_missing_published_partitions(self):
        data = coverage([80, 80], 160)
        data[QUALITY].clear()
        with self.assertRaisesRegex(ValueError, "^Missing published date quality$"):
            load(data)
        with self.assertRaisesRegex(ValueError, "^Inconsistent calendar and quality totals$"):
            load(coverage([], 160))
        # A complete quality partition can have no valid calendar records.
        load(coverage([], 0))
        load(coverage([80, 75], 155))
        load(coverage([80, 80], 160))

    def test_label_only_record_capacity(self):
        for region in (False, True):
            for count, support in ((33, 5), (21, 8)):
                with self.subTest(region=region, count=count), self.assertRaisesRegex(
                        ValueError, "^Unsupported coverage labels$"):
                    load(labels(count, region=region, support=support))
            load(labels(31, region=region))
            mixed = labels(2, region=region)
            mixed[REGIONS if region else YEARS][1]["support_k"] = 6
            with self.assertRaisesRegex(ValueError, "^Mixed disclosure thresholds in one partition$"):
                load(mixed)

    def test_supported_years_need_valid_dates(self):
        for count, valid in ((1, 0), (2, 5), (3, 10)):
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "^Unsupported calendar labels$"):
                load(labels(count, quality=valid))
        # Other valid dates can belong to undisplayed years.
        load(labels(2, quality=15))
        load(labels(2))

    def test_selected_field_availability(self):
        for data, available in ((coverage([80, 80], 160), 0), (coverage([155]), 150), (labels(2), 5)):
            with self.subTest(available=available), self.assertRaisesRegex(
                    ValueError, "^Date coverage exceeds available records$"):
                load(availability(data, available))
        data = coverage([80, 75], 155)
        data[QUALITY][1]["quality_state"] = "missing"
        load(availability(data, 155))
        # Recorded text need not parse as a valid calendar date.
        load(availability(coverage([80, 75], 155), 160))

    def test_source_people_bound_is_per_label(self):
        for region in (False, True):
            table = REGIONS if region else YEARS
            data = coverage([80, 80], region=region)
            for row in data[table]:
                row["support_k"] = 80
            load(data)  # The same 80 people may occur in both groups.
            for bad in (coverage([160], region=region), labels(1, region=region)):
                bad[table][0]["support_k"] = 81
                with self.assertRaisesRegex(ValueError, "^Unsupported date or region$"):
                    load(bad)

    def test_linked_subset_is_not_a_source_wide_cap(self):
        data = coverage([160], region=True)
        data[STATUS][0].update(table_name="oak", column_name="Flag")
        data[REGIONS][0].update(table_name="oak", region_column="Flag", n_rows=100, support_k=81)
        # The independently linked population of 80 has a narrower scope.
        load(data)

    def test_regional_and_date_capacity_are_separate(self):
        data = availability(coverage([], 0), 0)
        data[QUALITY][0]["quality_state"] = "missing"
        regional = coverage([155], region=True)
        field = data["field-evidence"][0]["column_name"]
        data[STATUS].append(dict(regional[STATUS][0], column_name=field))
        data[REGIONS].append(dict(regional[REGIONS][0], region_column=field))
        load(data)


if __name__ == "__main__":
    unittest.main()
