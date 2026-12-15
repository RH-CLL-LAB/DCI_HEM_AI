"""Synthetic-only tests for single-cell metadata resolution and ownership."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from screened import package
from screened.contract import Lookup
from screened.project import KEYS, catalogue
from screened.validate import SCHEMAS, validate
from test_owners import fictional_rows
from test_validate import IDENTITY, VOCABULARY, _fixtures, make_site


VERSION = dict(run=IDENTITY["run_id"], build=IDENTITY["build_id"])


def load(rows):
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "fixture"
        make_site(source, rows)
        package.verify_tree(source, "public-manifest.json")
        return validate(source, vocabulary=VOCABULARY)


def key_for(table, row):
    return {field: row[field] for field in KEYS[table].split()}


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = _fixtures()
        owner = rows["aggregate-products"][0]
        rows["aggregate-products"].extend(dict(owner, group_value=g) for g in ("recorded", "numeric", "parsed"))
        cls.tables = load(rows)
        cls.meta = catalogue(cls.tables)
        cls.lookup = Lookup(cls.tables)
        cls.sky = load(fictional_rows())

    def test_explicit_schema_including_empty_tables(self):
        meta = self.meta
        self.assertEqual(meta["version"], 2)
        self.assertEqual(meta["tables"].keys(), SCHEMAS.keys())
        self.assertFalse(meta["use"]["study_join_authorised"])
        self.assertFalse(meta["use"]["sum_people"])
        self.assertEqual(meta["use"]["date_authority"], "descriptive_only")
        self.assertEqual(meta["use"]["unit_authority"], "none_for_stored_values")
        for table, spec in meta["tables"].items():
            with self.subTest(table=table):
                self.assertEqual(spec["identity"], KEYS[table].split())
                self.assertEqual(spec["rows"], len(self.tables[table]))
                self.assertEqual(set(spec["columns"]), set(SCHEMAS[table].split()))
                self.assertEqual(spec["fields"].keys(), spec["types"].keys())
                self.assertTrue(spec["grain"] and spec["owner_role"] and spec["denominator"])
                for key in spec["columns"]:
                    field = spec["fields"][key]
                    self.assertIs(type(field["nullable"]), bool)
                    self.assertTrue(field["precision"] and field["role"])
                    self.assertEqual(field["type"], spec["types"][key])
        pop = meta["tables"]["source-populations"]
        self.assertNotIn("indirect", pop["states"]["route"])
        self.assertIn("indirect", pop["allowed_states"]["route"])
        self.assertFalse(pop["fields"]["people"]["nullable"])
        self.assertEqual(pop["fields"]["people"]["role"], "scoped_people")
        product = meta["tables"]["aggregate-products"]["fields"]
        self.assertTrue(product["record_count"]["nullable"])
        self.assertEqual(product["share_of_eligible"]["denominator"], "source-populations.eligible")
        self.assertFalse(product["share_of_eligible"]["rounded_zero_is_exact"])
        links = meta["tables"]["relationship-coverage"]["fields"]
        self.assertEqual(links["coverage_left"]["denominator"], "people_left")
        self.assertEqual(links["coverage_right"]["denominator"], "people_right")

    def test_each_unique_key_binds_to_exact_file_row_and_digest(self):
        files = {f["path"]: f["sha256"] for f in self.tables["public-manifest"]["files"]}
        for name, spec in self.meta["tables"].items():
            if not spec["identity"]:
                self.assertEqual(name, "atlas_temporal_date_quality")
                continue
            seen = set()
            for row in self.tables[name]:
                key = key_for(name, row)
                # The corresponding CSV key stays textual even for years.
                column = spec["identity"][0]
                result = self.lookup.resolve(name, key, column, **VERSION)
                self.assertEqual(result["decision"], "resolved")
                self.assertEqual(result["value"], row[column])
                ref = result["reference"]
                self.assertEqual(ref["key"], key)
                self.assertEqual(ref["file"], "downloads/" + name + ".csv")
                self.assertEqual(ref["sha256"], files[ref["file"]])
                self.assertEqual((ref["run"], ref["build"]), (VERSION["run"], VERSION["build"]))
                seen.add(tuple(key.items()))
            self.assertEqual(len(seen), len(self.tables[name]))

    def test_directed_joins_have_single_targets(self):
        joins = self.meta["joins"]
        for rule in joins:
            self.assertEqual(rule["max_matches_per_source_row"], 1)
            self.assertEqual(rule["target_columns"], KEYS[rule["target"]].split())
            self.assertIn(rule["cardinality"], ("one_to_one", "many_to_one"))
            self.assertFalse(rule["study_join_authorised"])
        owner = next(j for j in joins if j["name"] == "test_owner")
        self.assertEqual(owner["target_key"]["group_value"], "availability")
        self.assertEqual(owner["via"]["where"]["screen"], ["partial", "screened"])
        # The same descriptor has four nested rows. Exactly one is its parent.
        child = self.tables["test-coverage"][0]
        result = self.lookup.resolve("test-coverage", key_for("test-coverage", child), "person_count", **VERSION)
        self.assertEqual(result["owner"]["key"], dict(id="opaque-A", descriptor="X001", group_value="availability"))
        self.assertEqual(result["context"]["screen"], "partial")
        self.assertEqual(result["population"]["key"], dict(table_name="Oak"))
        self.assertEqual(result["value"], child["person_count"])

    def test_ownership_never_crosses_channels_or_multiplies(self):
        lookup = Lookup(self.sky)
        seen = {}
        for row in self.sky["test-coverage"]:
            key = key_for("test-coverage", row)
            result = lookup.resolve("test-coverage", key, "record_count", **VERSION)
            self.assertEqual(result["decision"], "resolved")
            self.assertEqual(result["owner"]["key"], dict(id=row["table_name"], descriptor=row["descriptor"],
                                                          group_value="availability"))
            self.assertEqual(result["context"]["field"], row["value_column"])
            self.assertEqual(result["states"]["metric"], row["metric"])
            seen[tuple(key.items())] = result["value"]
        self.assertEqual(len(seen), len(self.sky["test-coverage"]))
        first = key_for("test-coverage", self.sky["test-coverage"][0])
        for wrong in (dict(first, table_name="Dusk"), dict(first, value_column="RiseAlternate"),
                      dict(first, specimen="fictional"), dict(first, metric="year"), dict(descriptor=first["descriptor"])):
            result = lookup.resolve("test-coverage", wrong, "record_count", **VERSION)
            self.assertEqual(result["reason"], "no_binding")
            self.assertNotIn("value", result)

    def test_no_decision_from_blanks_holds_or_stale_references(self):
        def stopped(table, key, column, reason, **options):
            result = self.lookup.resolve(table, key, column, **{**VERSION, **options})
            self.assertEqual((result["decision"], result["reason"]), ("abstain", reason))
            self.assertTrue(result["next_step"])
            self.assertNotIn("value", result)
            return result
        source = dict(source_name="Oak")
        stopped("source-evidence", source, "n_rows", "wrong_version", build="stale")
        stopped("source-evidence", source, "n_rows", "wrong_version", run="stale")
        stopped("source-evidence", dict(source_name="OAK"), "n_rows", "no_binding")
        stopped("source-evidence", source, "n_rows", "unsupported_use", purpose="sum_people")
        stopped("source-evidence", source, "date_column", "uncertain_timing", purpose="event_time")
        stopped("relationship-coverage", dict(pair="comparison"), "shared", "unsupported_use", purpose="study_join")
        stopped("npu_display_dictionary", dict(code="X001"), "unit", "unverified_unit", purpose="stored_unit")
        stopped("atlas_temporal_date_quality", {}, "table_name", "context_only")
        product = key_for("aggregate-products", self.tables["aggregate-products"][1])
        stopped("aggregate-products", product, "record_count", "no_value")
        field = dict(source_name="Oak", column_name="Prøve")
        self.assertEqual(self.lookup.resolve("field-evidence", field, "n_missing", **VERSION)["value"], "0")
        year = dict(table_name="Oak", date_column="When", year="2040")
        result = stopped("atlas_temporal_coverage_years", year, "n_rows", "not_released")
        self.assertEqual(result["reference"]["key"], year)
        stopped("atlas_temporal_coverage_years", dict(year, year=2040), "n_rows", "no_binding")
        stopped("registry_field_summaries", dict(table_name="oak", source_column="Flag"),
                "category_counts_json", "not_released")

    def test_published_categories_do_not_release_an_empty_numeric_distribution(self):
        rows = _fixtures()
        rows["aggregate-products"] = rows["aggregate-products"][:1]
        rows["collection-outcomes"][1].update(previous="published", screen="withheld")
        rows["registry_field_summaries"][0].update(
            data_status="usable_values", publication_status="published", summary_status="published",
            n_valid=25, n_unrecognised=0, category_counts_json='[{"code":"amber","n":25}]',
            numeric_groups_json=" [ ] ")
        rows["field-evidence"][-1].update(
            release_status="published", registry_summary_status="published",
            distribution_denominator="n_valid_people_with_one_unambiguous_recognised_value")
        lookup = Lookup(load(rows))
        key = dict(table_name="oak", source_column="Flag")
        result = lookup.resolve("registry_field_summaries", key, "category_counts_json", **VERSION)
        self.assertEqual(result["decision"], "resolved")
        held = lookup.resolve("registry_field_summaries", key, "numeric_groups_json", **VERSION)
        self.assertEqual((held["decision"], held["reason"]), ("abstain", "not_released"))
        self.assertNotIn("value", held)

    def test_fail_closed_on_drift_in_already_checked_tables(self):
        for mutation in ("duplicate", "absent", "version", "state", "withheld", "cardinality", "ambiguous"):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                tables = deepcopy(self.tables)
                jobs = tables["collection-outcomes"]
                if mutation == "duplicate":
                    tables["aggregate-products"].append(tables["aggregate-products"][0].copy())
                elif mutation == "absent":
                    tables["aggregate-products"].pop(0)
                elif mutation == "version":
                    tables["test-coverage"][0]["run_id"] = "stale"
                elif mutation == "state":
                    jobs[0]["screen"] = "unknown"
                elif mutation == "withheld":
                    jobs[0]["screen"] = "withheld_sibling"
                elif mutation == "cardinality":
                    tables["registry-definition-review"].clear()
                else:
                    jobs.append(dict(jobs[0], id="another"))
                catalogue(tables)


if __name__ == "__main__":
    unittest.main()
