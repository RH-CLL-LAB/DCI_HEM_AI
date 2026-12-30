"""Synthetic fixtures only. Test validation, disclosure invariants and projection."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from screened import package
from screened.project import project
from screened.validate import SCHEMAS, disclosure_review_required, validate


IDENTITY = dict(run_id="illustration", build_id="fictional")
PROFILE = dict(revision="sample", threshold=12, laboratories=["Oak"], labels={"Violet": "Violet"})
VOCABULARY = {
    "specimen": {"unavailable"}, "result_type": {"unrecognised"}, "test_name": {"missing"},
    "observed_unit": {"unavailable", "fictional"}, "encoding": {"missing", "token:Y"},
    "descriptor": {"Violet"}, "category": {"amber", "green"},
}


def _fixtures():
    rows = {stem: [] for stem in SCHEMAS}

    def add(stem, **row):
        header = SCHEMAS[stem].split()
        if "contract" in header:
            row["contract"] = "atlas-return-v1"
        if "run_id" in header:
            row.update(IDENTITY)
        assert row.keys() <= set(header)
        rows[stem].append(row)

    for src, name, rid, size in (("Oak", "Prøve", "guild-A", 160), ("oak", "Flag", "guild-B", 100)):
        region = src == "Oak"
        scope = "whole_source" if region else "linked_only"
        eligible, excluded = (160, 0) if region else (80, 20)
        core = dict(source_name=src, source_id=src, table="shared", schema="grove", resource_id=rid,
                    dictionary_version="evidence-dictionary-v1", assigned_resource_id=rid, n_rows=size,
                    key_status=f"direct_{scope}_aggregate_counts_only", load_status="ok", source_status="profiled",
                    domain="Fiction", row_grain="Fictional observation", resource_label=src,
                    date_column="When" if region else "")
        add("source-evidence", **core, n_cols=2 if region else 1, count_rule="stored_rows_once_per_inventory",
            counted_rows=size)
        add("resource-guide", id=rid, label=src, sources=src, domain="Fiction")
        field = dict(**core, permitted_join="none_from_metadata_alone", stored_unit_status="unverified",
                     measurement_basis="source_records", denominator="stored_source_rows_including_repeats",
                     value_privacy_status="no_release_in_dictionary")
        add("field-evidence", **field, column_name=name, display_name=name, availability_privacy_status="screened_counts",
            n_available=size, n_missing=0, pct_available=100, pct_missing=0, release_status="not_applicable",
            registry_summary_status="" if region else "no_usable_values", reference_id="illustrative",
            registry_mapping_status="" if region else "recorded_codes_meaning_unverified",
            registry_denominator="" if region else "distinct_assessed_people_valid_missing_unrecognised_conflicting",
            distribution_denominator="" if region else "distribution_not_released",
            definition_status="documented_form_field", reference_locator="section-one")
        if region:
            add("field-evidence", **field, column_name="When", display_name="Observation window",
                availability_privacy_status="withheld_small_complementary_cells")
        add("source-populations", table_name=src, route="direct", denominator=scope, records=size,
            eligible=eligible, excluded=excluded, people=80, repeated=80 if region else 0)
        add("measurement-operations", table_name=src, dimension="laboratory" if region else "year",
            value_column=name if region else "", priority="standard", key_route="direct", status="withheld_privacy",
            denominator=scope, eligible_records=eligible, excluded_records=excluded, distinct_people=80,
            coverage_pct=100 if region else 80)
        add("atlas_temporal_coverage", table_name=src, date_column=core["date_column"], n_rows=size,
            date_privacy_status="withheld_exact_clinical_bounds")
    add("atlas_coverage_status", table_name="Oak", column_name="When", dimension="year",
        collection_status="complete", release_status="partial_labels_counts_withheld")
    add("atlas_temporal_coverage_years", table_name="Oak", date_column="When", year="2040",
        partition_complete="false", count_privacy_status="withheld_partition_counts",
        coverage_basis="person_supported_label_only", support_k=5, person_support_safe="true",
        outside_person_support_safe="true", outside_record_support_safe="true")
    add("npu_display_dictionary", code="X001", label="Oak marker", label_da="Træ", system="Fictional",
        unit="fictional")
    add("npu_dictionary_summary", metric="dictionary_codes", label="Definitions", value=1)
    add("collection-outcomes", id="opaque-A", source="Oak", field="Prøve", module="availability",
        previous="withheld", comparison="additional", review="units_unverified", state="complete",
        denominator="whole_source", unit_decision="unverified", basis="syntactic_result_check", screen="partial")
    add("aggregate-products", id="opaque-A", descriptor="X001", group_value="availability",
        person_count=40, record_count=80, repeated=40, scope="whole_source", share_of_eligible="0.5",
        basis="source_records_and_distinct_people", terminology="matched", local_group="matched",
        unit_status="no_unit_inference")
    add("test-coverage", table_name="Oak", value_column="Prøve", descriptor="X001", specimen="unavailable",
        result_type="unrecognised", test_name="missing", observed_unit="unavailable", metric="frequency",
        group_value="2_to_4", record_count=80, person_count=40, terminology_status="matched",
        local_group_status="matched", unit_status="unresolved")
    add("collection-outcomes", id="opaque-B", source="oak", field="Flag", module="encoding",
        previous="no_usable_values", comparison="unchanged", review="documented_form_field", state="complete",
        denominator="linked_only", unit_decision="not_applicable", basis="finite_encoding_only", screen="screened")
    for value, people in (("missing", 55), ("token:Y", 25)):
        add("aggregate-products", id="opaque-B", descriptor="all", group_value=value, person_count=people,
            scope="linked_only", basis="distinct_people_encoding_only", terminology="not_applicable",
            local_group="not_applicable", unit_status="no_unit_inference")
    add("registry-definition-sources", id="illustrative", title="Example handbook")
    definition = dict(table_name="oak", source_column="Flag", label="Marking")
    add("registry-definition-review", **definition, source_id="illustrative", locator="section-one",
        definition_status="documented_form_field", review_action="Check missing options.")
    add("registry_field_summaries", **definition, kind="categorical", contract_version="registry-summary-v2",
        mapping_status="recorded_codes_meaning_unverified",
        summary_method="complete_reviewed_recorded_codes", policy_version="registry-summary-v2", policy_checksum="d"*64,
        summary_status="no_usable_values", collection_status="complete", data_status="no_usable_values",
        publication_status="not_applicable", minimum_cell_count=5, unit_status="unverified",
        count_basis="distinct_people_one_unambiguous_value_per_field", category_counts_json="[]",
        numeric_groups_json="[]", denominator_n=80, n_valid=0, n_missing=55, n_unrecognised=25, n_conflicting=0)
    link = dict(id="comparison", left="guild-A", right="guild-B", route_status="reviewed_same_database")
    add("resource-pairs", **link)
    add("relationship-evidence", **link, permitted_use="reviewed_aggregate_check_only", person_join_authorized="FALSE")
    add("relationship-coverage", pair="comparison", left="guild-A", right="guild-B", status="published",
        cardinality="many_to_one", people_left=80, people_right=100, shared=40, only_left=40, only_right=60,
        coverage_left="0.5", coverage_right="0.4", time_scope="all_time_no_clinical_window", study_join_authorised="FALSE")
    return rows


def make_site(base, rows=None):
    """Write an independent miniature v1 projection, no source credentials."""
    if rows is None:
        rows = _fixtures()
    downloads = base / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    for name, items in rows.items():
        with (downloads / (name + ".csv")).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=SCHEMAS[name].split())
            writer.writeheader()
            writer.writerows(items)

    lineage = dict(software_sha256="a"*64, configuration_sha256="b"*64)
    new = dict(**IDENTITY, version="atlas-return-v1", collection=dict(run_id=IDENTITY["run_id"], **lineage),
               threshold=5, numeric_people=20, historical_operations=len(rows["measurement-operations"]),
               additional_checks=len(rows["collection-outcomes"]), source_key="source_name",
               field_key=["source_name", "column_name"], product_key=["id", "descriptor", "group_value"],
               inventory="collection-outcomes.csv")
    old = dict(**IDENTITY, contract="atlas-evidence-v1", renderer_sha256="c"*64, configuration_sha256="d"*64,
               collection=lineage, minimum_cell_count=5, minimum_numeric_people=20,
               source_key="source_name", profile_key=new["field_key"], sources="source-evidence.csv",
               fields="field-evidence.csv", relationships="relationship-evidence.csv",
               registry="registry_field_summaries.csv", definition_review="registry-definition-review.csv",
               operations="measurement-operations.csv",
               operation_interpretation=dict(identity=["table_name", "dimension", "value_column"]))
    for name, value in (("evidence-contract", old), ("rebuild-contract", new)):
        (downloads / (name + ".json")).write_text(package.encode(value), encoding="utf-8")
    files = package.inventory(base, ("public-manifest.json",))
    manifest = dict(**IDENTITY, schema_version=1, files=files,
                    outcomes=dict(collection="partial", interpretation="partial", website="complete"))
    (base / "public-manifest.json").write_text(package.encode(manifest), encoding="utf-8")
    return VOCABULARY


class ScreenedEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.site = self.root / "sample"
        self.rows = _fixtures()

    def check(self, *, vocabulary=VOCABULARY, prior_margins=None):
        make_site(self.site, self.rows)
        package.verify_tree(self.site, "public-manifest.json")
        return validate(self.site, vocabulary=vocabulary, prior_margins=prior_margins)

    def test_synthetic_projection_and_replay(self):
        tables = self.check()
        self.assertEqual(len(tables), len(SCHEMAS) + 3)
        self.assertEqual([r["source_name"] for r in tables["source-evidence"]], ["Oak", "oak"])
        self.assertEqual(tables["aggregate-products"][1]["record_count"], "")
        self.assertEqual(tables["field-evidence"][0]["n_missing"], "0")
        for name in ("first build", "second build"):
            target = self.root / name
            sizes, queue, totals = project(tables, target, PROFILE, [], "Read carefully", {("Oak", "Prøve"): ["Sample"]})
            self.assertEqual(totals["groups"], 3)
            self.assertEqual(totals["metrics"], 1)
            self.assertEqual(totals["released"], 2)
            self.assertEqual(queue[0]["queue"], "First review")
            self.assertIn("blanks", queue[0]["reason"])
            catalogue = json.loads((target / "catalogue.json").read_bytes())
            self.assertEqual(set(catalogue["tables"]), set(SCHEMAS))
            for key, size in sizes.items():
                with self.subTest(shard=key):
                    payload = (target / "parts" / (key + ".js")).read_bytes()
                    self.assertEqual(len(payload), size)
                    prefix = b"window.evidencePart("
                    self.assertTrue(payload.startswith(prefix) and payload.endswith(b");\n"))
                    identity, shard, content = json.loads(payload[len(prefix):-3])
                    self.assertEqual(identity, [*IDENTITY.values(), PROFILE["revision"]])
                    self.assertEqual(shard, key)
                    if shard == "test-0":
                        self.assertEqual(content[0][0], "X001")
                        self.assertEqual(content[0][2][0][2][0]["person_count"], "40")
                    if shard == "terms-0":
                        self.assertEqual(content[0][3], "Sample")
            pin = package.seal(target, {"input_sha256": package.digest(self.site / "public-manifest.json")})
            package.verify_tree(target, pin=pin)
        self.assertEqual(package.compare(self.root / "first build", self.root / "second build"),
                         dict(removed=[], added=[], changed=[], same_input=True))

    def test_identity_failures(self):
        for name, column, value in (
            ("collection-outcomes", "build_id", "stale"), ("aggregate-products", "run_id", "other"),
            ("measurement-operations", "value_column", "prøve"), ("field-evidence", "source_name", "oak"),
            ("test-coverage", "value_column", "other"), ("aggregate-products", "id", "orphan"),
            ("relationship-coverage", "left", "guild-B"), ("registry-definition-review", "source_column", "flag"),
            ("atlas_temporal_coverage_years", "date_column", "Prøve"),
        ):
            with self.subTest(name=name, column=column):
                self.rows = _fixtures()
                self.rows[name][0][column] = value
                with self.assertRaises(ValueError):
                    self.check()

    def test_duplicate_identity(self):
        for name in ("measurement-operations", "collection-outcomes", "field-evidence", "source-populations",
                     "relationship-coverage", "aggregate-products", "test-coverage"):
            with self.subTest(stem=name):
                self.rows = _fixtures()
                self.rows[name].append(self.rows[name][0].copy())
                with self.assertRaises(ValueError):
                    self.check()

    def test_disclosure_and_semantic_rejections(self):
        for name, index, column, value in (
            ("collection-outcomes", 0, "screen", "withheld_sibling"),
            ("collection-outcomes", 0, "state", "timeout"),
            ("collection-outcomes", 0, "unit_decision", "verified"),
            ("source-populations", 0, "repeated", 78),
            ("source-populations", 1, "denominator", "whole_source"),
            ("source-populations", 1, "records", "NaN"),
            ("test-coverage", 0, "unit_status", "verified"),
            ("test-coverage", 0, "specimen", "personal label"),
            ("test-coverage", 0, "record_count", 79),
            ("test-coverage", 0, "group_value", "5_plus"),
            ("relationship-coverage", 0, "study_join_authorised", "TRUE"),
            ("relationship-coverage", 0, "coverage_left", "0.4"),
            ("relationship-coverage", 0, "status", "needs_review"),
            ("relationship-evidence", 0, "person_join_authorized", "TRUE"),
            ("aggregate-products", 0, "scope", "linked_only"),
            ("aggregate-products", 0, "person_count", 4),
            ("aggregate-products", 0, "record_count", "9007199254740992"),
            ("aggregate-products", 0, "share_of_eligible", "0.500009"),
            ("aggregate-products", 1, "group_value", "nonreviewed"),
            ("aggregate-products", 1, "record_count", "0"),
            ("aggregate-products", 1, "person_count", 54),
            ("field-evidence", 0, "bound_display_unit", "fictional"),
            ("field-evidence", 0, "display_name", "<script>fail()</script>"),
            ("field-evidence", 0, "display_name", " =EXAMPLE(1)"),
            ("field-evidence", 1, "n_available", "0"),
            ("registry_field_summaries", 0, "n_missing", 56),
            ("registry_field_summaries", 0, "numeric_groups_json", '[{"band":"amber","n":10}]'),
            ("atlas_temporal_coverage_years", 0, "n_rows", 2),
        ):
            with self.subTest(name=name, column=column):
                self.rows = _fixtures()
                self.rows[name][index][column] = value
                with self.assertRaises(ValueError):
                    self.check()

    def test_numeric_gates_and_cross_contract_provenance(self):
        for update in ({"threshold": 4}, {"numeric_people": 19}, {"version": "legacy"}, {"additional_checks": 1},
                       {"collection": {"configuration_sha256": "e"*64, "software_sha256": "a"*64,
                                       "run_id": IDENTITY["run_id"]}}):
            with self.subTest(update=update):
                make_site(self.site)
                path = self.site / "downloads" / "rebuild-contract.json"
                path.write_text(package.encode(dict(json.loads(path.read_bytes()), **update)), encoding="utf-8")
                with self.assertRaises(ValueError):
                    validate(self.site)

    def test_blank_versus_rounded_zero(self):
        size = 200_000_000
        for row in self.rows["field-evidence"][:2]:
            row["n_rows"] = size
        self.rows["field-evidence"][0]["n_available"] = size
        self.rows["source-evidence"][0].update(n_rows=size, counted_rows=size)
        self.rows["atlas_temporal_coverage"][0]["n_rows"] = size
        self.rows["measurement-operations"][0]["eligible_records"] = size
        self.rows["source-populations"][0].update(records=size, eligible=size)
        self.rows["aggregate-products"][0]["share_of_eligible"] = "0"
        self.assertEqual(self.check()["aggregate-products"][0]["share_of_eligible"], "0")
        self.rows["aggregate-products"][0]["share_of_eligible"] = ""
        with self.assertRaises(ValueError):
            self.check()

    def test_nested_partition_and_complement(self):
        owner = self.rows["aggregate-products"][0]
        self.rows["aggregate-products"].extend(dict(owner, group_value=g) for g in ("numeric", "parsed", "recorded"))
        self.check()
        self.rows["aggregate-products"][-1].update(record_count=79, repeated=35, share_of_eligible="0.49375")
        with self.assertRaises(ValueError):
            self.check()

    def test_multiple_scopes(self):
        row = self.rows["test-coverage"][0]
        row.update(metric="scope", group_value="observed_category", record_count=40, person_count=20)
        self.rows["test-coverage"].append(dict(row, observed_unit="fictional", unit_status="observed_unverified"))
        self.check()
        row["person_count"] = 19
        with self.assertRaises(ValueError):
            self.check()

    def test_annual_people_may_repeat(self):
        row = self.rows["test-coverage"][0]
        row.update(metric="year", group_value="2041", record_count=40, person_count=30)
        self.rows["test-coverage"].append(dict(row, group_value="2042"))
        self.check()
        self.rows["test-coverage"][-1].update(metric="frequency", group_value="1", person_count=40)
        with self.assertRaises(ValueError):
            self.check()

    def test_annual_person_complement_boundaries(self):
        # Fifteen members attend only the first year. A varying number
        # attend only the second and all other members attend both. There
        # are ten extra visits in the second year. Each cell by itself is safe.
        self.rows["aggregate-products"][0].update(record_count=90, share_of_eligible="0.5625")
        self.rows["source-populations"][0]["repeated"] = 60
        template = dict(self.rows["test-coverage"][0], metric="year")
        for outside in (0, 1, 4, 5, 6):
            with self.subTest(outside=outside):
                self.rows["test-coverage"] = [
                    dict(template, group_value="2041", record_count=55-outside, person_count=40-outside),
                    dict(template, group_value="2042", record_count=35+outside, person_count=25),
                ]
                if 0 < outside < 5:
                    with self.assertRaisesRegex(ValueError, "^Unsafe count or complement$"):
                        self.check()
                else:
                    self.check()

    def test_complete_two_year_overlap_boundaries(self):
        template = dict(self.rows["test-coverage"][0], metric="year", record_count=40)
        for overlap in (0,1,4,5):
            with self.subTest(overlap=overlap):
                self.rows["test-coverage"] = [
                    dict(template, group_value="2041", person_count=20+overlap),
                    dict(template, group_value="2042", person_count=20)]
                if overlap:
                    # Moving only the person margin while holding both
                    # volumes at forty would require a negative allocation.
                    with self.assertRaisesRegex(ValueError, "^Impossible joint population support$"):
                        self.check()
                self.rows["test-coverage"][0]["record_count"] = 40 + overlap
                self.rows["test-coverage"][1]["record_count"] = 40 - overlap
                self.assertEqual(disclosure_review_required(self.check()), 0 < overlap < 5)

    def test_annual_spanning_people_in_larger_partitions(self):
        # Every person has two records. Move one record per selected person
        # to a different year. A membership is additional only in that year.
        template = dict(self.rows["test-coverage"][0], metric="year")
        for groups in range(3, 7):
            cohorts = [12, 8] + [5] * (groups - 3) + [20 - 5 * (groups - 3)]
            for spanning in (0, 1, 4, 5):
                with self.subTest(groups=groups, spanning=spanning):
                    self.rows["test-coverage"] = [
                        dict(template, group_value=str(i + 2040),
                             person_count=p + (spanning if i == 1 else 0),
                             record_count=2*p + (-spanning if i == 0 else spanning if i == 1 else 0))
                        for i, p in enumerate(cohorts)
                    ]
                    self.assertEqual(disclosure_review_required(self.check()), 0 < spanning < 5)

    def test_annual_membership_excess_is_only_a_bound(self):
        # The same totals can describe four people in three years, or
        # eight people in two. The second interpretation is forced only
        # if the owner has exactly two records for every person.
        template = dict(self.rows["test-coverage"][0], metric="year")
        self.rows["test-coverage"] = [
            dict(template, group_value=str(2040+i), person_count=16, record_count=n)
            for i, n in enumerate((26, 27, 27))
        ]
        self.rows["source-populations"][0]["repeated"] = 60
        # The original margins force small individual pairs despite a
        # safe total. A single pair of eight is a safe control instead.
        self.assertTrue(disclosure_review_required(self.check()))
        for row, count in zip(self.rows["test-coverage"], (24, 24, 32)):
            row["record_count"] = count
        self.assertFalse(disclosure_review_required(self.check()))
        self.rows["aggregate-products"][0]["repeated"] = 20
        self.assertTrue(disclosure_review_required(self.check()))

    def test_repeater_subset_in_its_own_source(self):
        for repeat in (20, 40, 41, 44, 45):
            with self.subTest(repeat=repeat):
                self.rows["source-populations"][0]["repeated"] = repeat
                if repeat < 40:
                    with self.assertRaisesRegex(ValueError, "^Impossible source repeat support$"):
                        self.check()
                else:
                    self.assertEqual(disclosure_review_required(self.check()), 40 < repeat < 45)
        # An owner with more than two visits for some members cannot
        # occur in a source where everyone visits exactly twice.
        self.rows["source-populations"][0]["repeated"] = 80
        self.rows["aggregate-products"][0].update(record_count=100, share_of_eligible="0.625")
        self.rows["test-coverage"] = []
        with self.assertRaisesRegex(ValueError, "^Impossible source repeat support$"):
            self.check()

    def test_nested_repeater_margins(self):
        # This fixture deliberately includes whitespace-only values. The text
        # parser can classify these as missing even when the field profiler
        # counts them. Isolate repeater margins from unknown-type review.
        self.rows["field-evidence"][0]["column_type"] = "text"
        self.rows["test-coverage"] = []
        self.rows["source-populations"][0]["repeated"] = 50
        base = self.rows["aggregate-products"][:]
        base[0].update(record_count=100, repeated=30, share_of_eligible="0.625")

        def part(group, n, p, r):
            return dict(base[0], group_value=group, record_count=n, person_count=p,
                        repeated=r, share_of_eligible=str(n/160))

        for outside in (0, 1, 4, 5):
            left = (60-2*outside, 30-outside, 30-outside)
            right = (40+2*outside, 20+outside, 10)
            for syntax in (False, True):
                with self.subTest(syntax=syntax, outside=outside):
                    self.rows["aggregate-products"] = base + (
                        [part("recorded", 100, 40, 30), part("numeric", *left),
                         part("parsed", *left), part("invalid", *right)] if syntax else
                        [part("recorded", *left), part("missing", *right)])
                    self.assertEqual(disclosure_review_required(self.check()), 0 < outside < 5)

    def test_complete_source_partition_overlap(self):
        self.rows["source-populations"][0]["repeated"] = 60
        self.rows["collection-outcomes"].append(dict(
            self.rows["collection-outcomes"][0], id="calendar", module="annual", field="When",
            review="timing_unconfirmed", unit_decision="not_applicable",
            basis="descriptive_date_only", screen="screened"))
        base = self.rows["aggregate-products"][:]
        # Five extra memberships can belong to just three people here.
        # Ten require at least five people in a three-group partition.
        for extra, held in ((0, False), (1, True), (4, True), (5, True), (10, False)):
            with self.subTest(extra=extra):
                self.rows["aggregate-products"] = base + [
                    dict(base[0], id="calendar", descriptor="all", group_value=str(2040+i),
                         terminology="not_applicable", local_group="not_applicable",
                         record_count=n, person_count=p, repeated=r, share_of_eligible=str(n/160))
                    for i, (n, p, r) in enumerate(((40, 20, 20), (40, 20, 20),
                                                   (80, 40+extra, 20+extra)))
                ]
                self.assertEqual(disclosure_review_required(self.check()), held)

    def test_complete_syntax_partition_overlap(self):
        self.rows["test-coverage"] = []
        self.rows["source-populations"][0]["repeated"] = 50
        base = self.rows["aggregate-products"][:]
        base[0].update(record_count=100, repeated=30, share_of_eligible="0.625")
        for extra, held in ((0, False), (1, True), (4, True), (5, True), (10, False)):
            with self.subTest(extra=extra):
                self.rows["aggregate-products"] = base + [dict(base[0], group_value="recorded")] + [
                    dict(base[0], group_value=group, record_count=n, person_count=p,
                         repeated=r, share_of_eligible=str(n/160))
                    for group, n, p, r in (("numeric", 25, 10, 10), ("parsed", 25, 10, 10),
                                           ("invalid", 25, 10, 10),
                                           ("qualitative", 50, 20+extra, 10+extra))
                ]
                self.assertEqual(disclosure_review_required(self.check()), held)

    def test_build_rejects_bad_support_and_holds_unsafe_packages(self):
        from test_build import build, sample
        for label in ("impossible", "margin", "annual"):
            with self.subTest(case=label):
                rows = _fixtures()
                if label == "annual":
                    rows["test-coverage"] = [
                        dict(rows["test-coverage"][0], metric="year", group_value=str(2040+i),
                             record_count=n, person_count=p)
                        for i, (n, p) in enumerate(((23, 12), (21, 11), (36, 18)))
                    ]
                else:
                    rows["source-populations"][0]["repeated"] = 20 if label == "impossible" else 41
                cfg = sample(self.root/label, rows)
                error = ("Impossible source repeat support" if label == "impossible" else
                         "Disclosure review required before release")
                with self.assertRaisesRegex(ValueError, "^" + error + "$"):
                    build.build(**cfg)
                self.assertFalse(cfg["output"].exists())
                if label == "impossible":
                    with self.assertRaisesRegex(ValueError, "^" + error + "$"):
                        build.build(**cfg, review_only=True)
                    self.assertFalse(cfg["output"].exists())
                else:
                    pin = build.build(**cfg, review_only=True)
                    meta = package.verify_tree(cfg["output"], pin=pin)
                    self.assertTrue(meta["review_only"] and meta["disclosure_hold"])

    def test_annual_feasibility_without_summing_distinct_people(self):
        template = dict(self.rows["test-coverage"][0], metric="year", record_count=40)
        for sizes, valid in (((20, 20), True), ((25, 25), True), ((15, 20), False), ((20, 15), False)):
            with self.subTest(sizes=sizes):
                self.rows["test-coverage"] = [
                    dict(template, group_value=str(year), person_count=p)
                    for year, p in enumerate(sizes, 2041)
                ]
                if valid:
                    self.check()
                else:
                    with self.assertRaisesRegex(ValueError, "^Impossible annual person coverage$"):
                        self.check()
        # Too many memberships across two years for so few repeaters.
        self.rows["source-populations"][0]["repeated"] = 50
        self.rows["aggregate-products"][0]["repeated"] = 20
        self.rows["test-coverage"] = [dict(template, group_value=y, person_count=35)
                                      for y in ("2041", "2042")]
        with self.assertRaisesRegex(ValueError, "^Impossible annual person coverage$"):
            self.check()

    def test_frequency_singleton_and_repeater_reconciliation(self):
        self.rows["source-populations"][0]["repeated"] = 60
        owner = self.rows["aggregate-products"][0]
        owner["repeated"] = 30
        # A single multi-visit bucket cannot include the owner's singletons.
        with self.assertRaisesRegex(ValueError, "^Frequency partition disagrees with repeat support$"):
            self.check()
        template = self.rows["test-coverage"][0]
        self.rows["test-coverage"] = [
            dict(template, group_value=b, person_count=p, record_count=n)
            for b, p, n in (("5_plus", 5, 25), ("1", 15, 15), ("2_to_4", 20, 40))
        ]
        # Record and person totals reconcile, but the split still disagrees.
        with self.assertRaisesRegex(ValueError, "^Frequency partition disagrees with repeat support$"):
            self.check()
        owner["repeated"] = 25
        self.check()
        self.rows["test-coverage"].pop(1)
        self.rows["test-coverage"][1]["record_count"] = 55
        with self.assertRaisesRegex(ValueError, "^Frequency partition disagrees with repeat support$"):
            self.check()

    def test_complete_breakdown_bounds_repeat_support(self):
        template = self.rows["test-coverage"][0]
        # All members repeat. If membership totals are already exact, a
        # singleton in either group cannot be rescued by the other group.
        for metric in ("year", "scope"):
            for parts, valid in ((((30, 30), (50, 10)), False), (((60, 30), (20, 10)), True)):
                with self.subTest(metric=metric, parts=parts):
                    self.rows["test-coverage"] = [
                        dict(template, metric=metric, record_count=n, person_count=p,
                             group_value=str(2040+i) if metric == "year" else "observed_category",
                             observed_unit="fictional" if i and metric == "scope" else "unavailable",
                             unit_status="observed_unverified" if i and metric == "scope" else "unresolved")
                        for i, (n, p) in enumerate(parts)
                    ]
                    if valid:
                        self.check()
                    else:
                        with self.assertRaisesRegex(ValueError, "^Impossible (annual person coverage|scope repeat support)$"):
                            self.check()
        # Repetition across years can supply all, some or too few of the
        # required repeaters without a repeat within the first year.
        for parts, valid in ((((40, 40), (40, 40)), True), (((50, 35), (30, 25)), True),
                             (((30, 30), (50, 20)), False)):
            with self.subTest(years=parts):
                self.rows["test-coverage"] = [dict(template, metric="year", group_value=str(2040+i),
                                                   record_count=n, person_count=p)
                                              for i, (n, p) in enumerate(parts)]
                if valid:
                    self.check()
                else:
                    with self.assertRaisesRegex(ValueError, "^Impossible annual person coverage$"):
                        self.check()

    def test_complete_recording_and_syntax_partitions(self):
        self.rows["test-coverage"] = []
        self.rows["source-populations"][0]["repeated"] = 60
        base = self.rows["aggregate-products"][:]

        def part(group, n, p, r):
            return dict(base[0], group_value=group, record_count=n, person_count=p,
                        repeated=r, share_of_eligible=str(n/160))

        for repeats, left, right, valid in (
            (40, (40, 15, 15), (40, 15, 15), False),  # Insufficient union
            (40, (40, 20, 10), (40, 20, 10), False),  # Too few repeaters
            (20, (60, 30, 30), (20, 10, 10), False),  # Too many in one group
            (40, (40, 40, 0), (40, 40, 0), True),     # Repeats only across groups
            (40, (40, 20, 20), (40, 20, 20), True),   # All repeats within groups
        ):
            base[0]["repeated"] = repeats
            for syntax in (False, True):
                with self.subTest(repeats=repeats, left=left, right=right, syntax=syntax):
                    additions = ([part("recorded", 80, 40, repeats), part("numeric", *left),
                                  part("parsed", *left), part("invalid", *right)] if syntax else
                                 [part("recorded", *left), part("missing", *right)])
                    self.rows["aggregate-products"] = base + additions
                    if valid:
                        self.check()
                    else:
                        with self.assertRaisesRegex(ValueError, "^Impossible nested person or repeat support$"):
                            self.check()

    def test_complete_source_partition_requires_population_support(self):
        for module in ("annual", "candidate_year"):
            self.rows = _fixtures()
            candidate = module == "candidate_year"
            self.rows["collection-outcomes"].append(dict(
                self.rows["collection-outcomes"][0], id="calendar", module=module, field="When",
                review="diagnostic_only" if candidate else "timing_unconfirmed", unit_decision="not_applicable",
                basis="descriptive_date_only", screen="screened"))
            products = self.rows["aggregate-products"]
            products.append(dict(
                products[0], id="calendar", descriptor="all", group_value="2041",
                terminology="not_applicable", local_group="not_applicable", share_of_eligible="1",
                record_count=160, basis="candidate_year_only" if candidate else "source_records_and_distinct_people"))
            for people, repeated in ((40, 40), (80, 60), (80, 80)):
                with self.subTest(module=module, people=people, repeated=repeated):
                    products[-1].update(person_count=people, repeated=repeated)
                    if (people, repeated) == (80, 80):
                        self.check()
                    else:
                        with self.assertRaisesRegex(ValueError, "^Impossible nested person or repeat support$"):
                            self.check()

    def test_withheld_result_channel_cannot_borrow_owner(self):
        jobs, operations = self.rows["collection-outcomes"], self.rows["measurement-operations"]
        jobs.append(dict(jobs[0], id="held", field="When", screen="withheld_sibling"))
        operations.append(dict(operations[0], value_column="When"))
        self.check()
        child = self.rows["test-coverage"][0]
        child["value_column"] = "When"
        with self.assertRaisesRegex(ValueError, "^Test breakdown without an owner$"):
            self.check()
        self.rows["aggregate-products"].append(dict(self.rows["aggregate-products"][0], id="held"))
        with self.assertRaisesRegex(ValueError, "^Product inventory and release decisions disagree$"):
            self.check()
        jobs[-1]["screen"] = "screened"
        with self.assertRaisesRegex(ValueError, "^Multiple representations for one descriptor$"):
            self.check()

    def test_nested_partition_cannot_supply_a_second_margin(self):
        products = self.rows["aggregate-products"]
        products.extend([
            dict(products[0], group_value="recorded", record_count=60, person_count=30,
                 repeated=30, share_of_eligible="0.375"),
            dict(products[0], group_value="missing", record_count=20, person_count=10,
                 repeated=10, share_of_eligible="0.125"),
        ])
        with self.assertRaisesRegex(ValueError, "^Overlapping nested partitions$"):
            self.check()
        self.rows["test-coverage"] = []
        self.check()
        self.rows["aggregate-products"] = products[:3] + [
            dict(products[0], group_value="recorded", repeated=30)]
        with self.assertRaisesRegex(ValueError, "^Identical record sets disagree on person support$"):
            self.check()

    def test_linked_population_has_no_whole_source_breakdown(self):
        route = "direct_linked_only_aggregate_counts_only"
        self.rows["source-evidence"][0]["key_status"] = route
        for row in self.rows["field-evidence"][:2]:
            row["key_status"] = route
        self.rows["source-populations"][0].update(denominator="linked_only", eligible=120,
                                                  excluded=40, repeated=40)
        self.rows["measurement-operations"][0].update(denominator="linked_only", eligible_records=120,
                                                       excluded_records=40, coverage_pct=75)
        self.rows["collection-outcomes"][0]["denominator"] = "linked_only"
        self.rows["aggregate-products"][0].update(scope="linked_only", share_of_eligible="0.666667")
        with self.assertRaisesRegex(ValueError, "^Wrong test scope$"):
            self.check()
        self.rows["test-coverage"] = []
        self.check()

    def test_distinct_specimens_are_never_one_time_or_frequency_partition(self):
        vocabulary = dict(VOCABULARY, specimen={"leaf", "wood"})
        template = self.rows["test-coverage"][0]
        for metric, labels in (("year", ("2040", "2041")), ("frequency", ("2_to_4", "2_to_4")),
                               ("scope", ("observed_category", "observed_category"))):
            with self.subTest(metric=metric):
                self.rows["test-coverage"] = [
                    dict(template, metric=metric, group_value=value, specimen=specimen,
                         person_count=20, record_count=40)
                    for specimen, value in zip(("leaf", "wood"), labels)
                ]
                if metric == "scope":
                    self.check(vocabulary=vocabulary)
                else:
                    with self.assertRaisesRegex(ValueError, "^Multiple scopes in a single test partition$"):
                        self.check(vocabulary=vocabulary)

    def test_prior_margin_bounds_and_exact_comparability(self):
        old = {r["table_name"]: {key: r[key] for key in ("route", "denominator", "eligible", "excluded", "people")}
               for r in self.rows["source-populations"]}
        self.check(prior_margins=old)
        for field in ("eligible", "excluded", "people"):
            for delta in (-5, -4, 1, 5):
                with self.subTest(field=field, delta=delta):
                    source = "oak" if field == "excluded" else "Oak"
                    changed = dict(old[source])
                    changed[field] += delta
                    prior = {**old, source: changed}
                    if abs(delta) >= 5:
                        self.check(prior_margins=prior)
                    else:
                        with self.assertRaisesRegex(ValueError, "^Unsafe count or complement$"):
                            self.check(prior_margins=prior)
        for prior in ({}, {"oak": old["oak"]}, dict(old, oak=old["Oak"]),
                      dict(old, oak=dict(old["oak"], route="indirect")),
                      dict(old, Oak=dict(old["Oak"], people=None)),
                      dict(old, Oak=dict(old["Oak"], excluded=False))):
            with self.subTest(invalid=True), self.assertRaises(ValueError) as error:
                self.check(prior_margins=prior)
            self.assertNotRegex(str(error.exception), r"[0-9]|[Oo]ak")

    def test_registry_release_and_holds(self):
        summary = self.rows["registry_field_summaries"][0]
        field = self.rows["field-evidence"][-1]
        job = self.rows["collection-outcomes"][1]
        self.rows["aggregate-products"] = self.rows["aggregate-products"][:1]
        summary.update(data_status="usable_values", publication_status="published", summary_status="published",
                       n_valid=25, n_unrecognised=0, category_counts_json='[{"code":"amber","n":25}]')
        field.update(release_status="published", registry_summary_status="published",
                     distribution_denominator="n_valid_people_with_one_unambiguous_recognised_value")
        job.update(previous="published", screen="withheld")
        self.check()
        for bad in ('[{"code":"amber","n":24}]', '[{"code":"amber","n":25,"raw":"unexpected"}]',
                    '[{"code":"amber","n":21},{"code":"green","n":4}]', '[{"code":"unreviewed","n":25}]'):
            with self.subTest(category=bad):
                summary["category_counts_json"] = bad
                with self.assertRaises(ValueError):
                    self.check()

    def test_alias_and_absence(self):
        src = dict(self.rows["source-evidence"][1], source_id="shadow", source_name="Shadow", alias_of="oak",
                   counted_rows=0, source_status="alias", count_rule="excluded_repeated_inventory")
        self.rows["source-evidence"].append(src)
        self.rows["resource-guide"][1]["sources"] = "oak | Shadow"
        self.rows["atlas_temporal_coverage"].append(dict(self.rows["atlas_temporal_coverage"][1], table_name="Shadow"))
        self.rows["field-evidence"].append(dict(self.rows["field-evidence"][-1], source_id="shadow", source_name="Shadow",
            measurement_basis="schema_only", denominator="no_field_profile",
            alias_of="oak", source_status="alias", column_name="Absent", registry_summary_status="", n_available="",
            n_missing="", pct_available="", pct_missing="", availability_privacy_status="not_profiled"))
        self.check()
        src["counted_rows"] = 100
        with self.assertRaises(ValueError):
            self.check()
        src["counted_rows"] = 0
        self.rows["collection-outcomes"].append(dict(self.rows["collection-outcomes"][1], id="placeholder",
            field="Absent", state="field_absent", screen="unavailable", review="exact_identity_unresolved",
            previous="field_absent"))
        self.rows["registry-definition-review"].append(dict(self.rows["registry-definition-review"][0],
            source_column="Absent", definition_status="exact_identity_unresolved"))
        self.rows["registry_field_summaries"].append(dict(self.rows["registry_field_summaries"][0],
            source_column="Absent", data_status="unknown", collection_status="field_absent", summary_status="field_absent",
            denominator_n="", n_valid="", n_unrecognised="", n_missing="", n_conflicting=""))
        self.check()
        self.rows["field-evidence"][2]["column_name"] = "Absent"
        with self.assertRaises(ValueError):
            self.check()

    def test_mutated_member_and_unexpected_schema(self):
        for header in ("unexpected", "run_id"):
            make_site(self.site)
            path = self.site / "downloads" / "source-evidence.csv"
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace("source_id", header, 1), encoding="utf-8")
            with self.assertRaises(ValueError):
                package.verify_tree(self.site, "public-manifest.json")
            with self.assertRaises(ValueError):
                validate(self.site)

    def test_archive_path_rejection(self):
        for path in ("../escape", "/absolute", "a\\b", "AUX.txt", "a/b.", "a//b", "a\0b"):
            with self.subTest(name=path):
                sample = self.root / "example.zip"
                # ZipFile normalises path separators and truncates NUL on
                # write. Inject those two adversarial names at the byte level.
                inject = "\\" in path or "\0" in path
                with ZipFile(sample, "w") as archive:
                    archive.writestr("a/b" if inject else path, b"x")
                if inject:
                    sample.write_bytes(sample.read_bytes().replace(b"a/b", path.encode()))
                with self.assertRaises(ValueError):
                    package.verify_zip(sample, package.digest(sample))

    def test_bad_json(self):
        for payload in ('{"duplicate":1,"duplicate":1}', '{"constructor":{}}', '{"value":NaN}'):
            make_site(self.site)
            (self.site / "downloads" / "evidence-contract.json").write_text(payload, encoding="utf-8")
            with self.assertRaises(ValueError):
                validate(self.site)


if __name__ == "__main__":
    unittest.main()
