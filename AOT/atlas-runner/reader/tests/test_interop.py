"""Fictional R producer -> CSV -> verified reader and projection tests."""
import csv
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_contract import Lookup, ReviewContext, VERSION, decision_for, load
from test_build import build, sample
from test_owners import browser
from test_validate import PROFILE, _fixtures
from screened.project import project
from screened.validate import disclosure_review_required


def comparison():
    data = _fixtures()
    for table in ("source-evidence", "field-evidence"):
        for field in data[table]:
            if field["source_name"] == "oak":
                field["key_status"] = "direct_whole_source_aggregate_counts_only"
    data["source-populations"][0].update(repeated=40)
    data["source-populations"][1].update(denominator="whole_source", eligible=100, excluded=0, repeated=20)
    data["measurement-operations"][1].update(denominator="whole_source", eligible_records=100,
                                              excluded_records=0, coverage_pct=100)
    data["collection-outcomes"][1].update(denominator="whole_source")
    for group in data["aggregate-products"]:
        group.update(scope="whole_source")
    data["relationship-coverage"][0].update(people_right=80, only_right=40, coverage_right="0.5")
    return data


def band(name, records, people):
    data = comparison()
    data["aggregate-products"][0].update(record_count=records, person_count=people,
                                         repeated=people, share_of_eligible=str(records / 160))
    data["test-coverage"][0].update(group_value=name, record_count=records, person_count=people)
    return data


def coverage(counts, quality=None, region=False):
    data = _fixtures()
    job = data["atlas_coverage_status"][0]
    job.update(release_status="published", dimension="region" if region else "year")
    data["atlas_temporal_coverage_years"].clear()
    basis = "person_supported_complete_partition"
    for i, count in enumerate(counts):
        args = dict(table_name="Oak", n_rows=count, pct_rows=str(100 * count / 160), support_k=5,
                    partition_complete="true", count_privacy_status="published", person_support_safe="true",
                    outside_record_support_safe="true", outside_person_support_safe="true")
        if region:
            data["atlas_spatial_region_counts"].append(dict(args, region_column="When",
                                                           region_code=str(i), count_basis=basis))
        else:
            data["atlas_temporal_coverage_years"].append(dict(args, date_column="When",
                                                             year=str(2012+i), coverage_basis=basis))
    if quality is not None:
        data["atlas_coverage_status"].append(dict(job, dimension="date_quality"))
        for state, n in (("valid", quality), ("unrecognised", 160-quality)):
            if n:
                data["atlas_date_quality_counts"].append(dict(table_name="Oak", date_column="When",
                    quality_state=state, n_rows=n, partition_complete="true", support_k=5, person_support_safe="true",
                    outside_record_support_safe="true", outside_person_support_safe="true"))
    return data


class InteropTests(unittest.TestCase):
    def test_frequency_edges(self):
        for name, anchor, direction in (("2_to_4", 40, 1), ("2_to_4", 80, -1), ("5_plus", 50, 1)):
            for gap in (0, 1, 4, 5):
                with self.subTest(band=name, anchor=anchor, gap=gap):
                    people = 10 if name == "5_plus" else 20
                    data = band(name, anchor + direction * gap, people)
                    # Add another class so the total repeat excess does not mask a lower-edge risk.
                    if anchor == 40:
                        data["test-coverage"].append(dict(data["test-coverage"][0],
                            group_value="5_plus", person_count=10, record_count=50))
                        data["aggregate-products"][0].update(record_count=90+gap, person_count=30,
                            repeated=30, share_of_eligible=str((90+gap)/160))
                    self.assertEqual(disclosure_review_required(load(data)), gap in (1, 4))

    def test_displayed_complements(self):
        for region in (True, False):
            for counts in ([159], [70, 86], [70, 89]):
                with self.subTest(region=region, counts=counts), self.assertRaises(ValueError):
                    load(coverage(counts, region=region))
            for counts in ([75, 80], [75, 85]):
                load(coverage(counts, region=region))

    def test_complete_rule_matched_dates(self):
        for valid in (0, 115, 160):
            with self.subTest(valid=valid), self.assertRaises(ValueError):
                load(coverage([80, 65], valid))
        load(coverage([80, 65], 145))
        load(_fixtures())  # Label-only dates make no numerical claim.

    def test_matching_side_repeat_limits(self):
        for label in ("one_to_one", "one_to_many"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                data = comparison()
                data["source-populations"][0]["repeated"] = 80
                data["relationship-coverage"][0].update(cardinality=label)
                load(data)
        for label, n in (("no_matches", 40), ("many_to_one", 0), ("mixed_direction", 5)):
            with self.subTest(label=label), self.assertRaises(ValueError):
                data = comparison()
                data["relationship-coverage"][0].update(cardinality=label, shared=n, only_left=80-n,
                    only_right=80-n, coverage_left=str(n/80), coverage_right=str(n/80))
                load(data)

    def producer(self):
        root = Path(__file__).resolve().parents[2]
        result = subprocess.run([os.environ.get("RSCRIPT", "Rscript"), "--vanilla",
            "reader/tests/relationship_fixture.R"], cwd=root, capture_output=True, check=True, timeout=90)
        rows = list(csv.DictReader(StringIO(result.stdout.decode("utf-8"))))
        return {r.pop("case"): r for r in rows}

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
    def test_relation_page_distinguishes_zero_mixed_and_unmeasured(self):
        examples = self.producer()
        for case, message in (("none", "No shared people"), ("mixed", "different matched people"),
                              ("budget_skipped", "query budget"), ("query_failed", "query failed")):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as work:
                data = comparison()
                data["relationship-coverage"][0].update(examples[case])
                args = sample(Path(work)/"sample", data)
                build.build(**args)
                page = browser(args["output"], "links?pair=comparison")
                self.assertIn('data-ready="links"', page)
                self.assertIn(message, page)
                self.assertEqual('Shared people' in page, case in {"none", "mixed"})

    def test_r_producer_projection(self):
        rows = self.producer()
        published = dict(single="one_to_one", left="many_to_one", right="one_to_many",
                         both="many_to_many", mixed="mixed_direction", none="no_matches")
        other = {"needs_review", "requires_bridge", "source_unavailable", "binding_mismatch", "incomplete_keys",
                 "query_failed", "budget_skipped", "invalid_evidence", "not_collected", "stricter"}
        self.assertEqual(set(rows), set(published) | other | {"empty", "withheld"})
        for case, row in rows.items():
            with self.subTest(case=case):
                expected = {"empty":"empty_source", "withheld":"withheld_privacy",
                            "stricter":"withheld_privacy"}.get(case, case)
                self.assertEqual(row["status"], "published" if case in published else expected)
                self.assertEqual(row["cardinality"], published.get(case, "unassessed"))
                if case not in published:
                    self.assertFalse(any(v for k,v in row.items() if k not in ("cardinality","status")))
                data = comparison()
                if case in ("requires_bridge","needs_review"):
                    for table in ("relationship-evidence", "resource-pairs"):
                        data[table][0].update(route_status=case)
                    if case == "requires_bridge":
                        data["relationship-evidence"][0]["permitted_use"] = "blocked_missing_bridge"
                data["relationship-coverage"][0].update(row)
                tables = load(data)
                decision = decision_for(tables, review_only=True)
                context = ReviewContext.for_private_review(decision, purpose="verification")
                private = Lookup(tables, decision=decision, review_context=context)
                args = "relationship-coverage", {"pair":"comparison"}, "shared"
                self.assertEqual(Lookup(tables, decision=decision).resolve(*args, **VERSION)["decision"], "abstain")
                result = private.resolve(*args, **VERSION)
                if case in published:
                    self.assertEqual(result["value"], row["shared"])
                    self.assertFalse(result["study_join_authorised"])
                else:
                    self.assertEqual(result["decision"], "abstain")
                    self.assertNotIn("value", result)
                with tempfile.TemporaryDirectory() as work:
                    site = Path(work)/"site"
                    project(tables, site, PROFILE, [], "Read carefully", {})
                    raw = (site/"parts"/"links.js").read_text(encoding="utf-8")
                    self.assertIn(json.dumps(row["status"]), raw)
                    self.assertIn(json.dumps(row["cardinality"]), raw)
                    if case == "none":
                        self.assertEqual(row["shared"], "0")
                        self.assertIn('"shared":"0"', raw)


if __name__ == "__main__":
    unittest.main()
