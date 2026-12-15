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
from screened.validate import SCHEMAS, validate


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

    def check(self):
        make_site(self.site, self.rows)
        package.verify_tree(self.site, "public-manifest.json")
        return validate(self.site, vocabulary=VOCABULARY)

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
