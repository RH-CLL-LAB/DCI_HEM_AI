"""Synthetic-only tests for single-cell metadata resolution and ownership."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from screened import package
from screened.contract import Lookup, ReviewContext, describe, release_decision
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
        from test_build import build, sample
        import json
        args = sample(Path(work)/"signed", rows)
        return build._read_inputs(args["archive"], args["input_sha256"],
                                  json.loads(args["settings"].read_bytes()), Path(work)/"checked",
                                  profile_sha256=args["config_sha256"], settings_bytes=args["settings"].read_bytes())


def key_for(table, row):
    return {field: row[field] for field in KEYS[table].split()}


def decision_for(t, **options):
    proof = t.registry_review
    settings = dict(revision="fiction-2", input_sha256=proof.archive or "a"*64,
                    profile_sha256=proof.profiles[0] if proof.profiles else "b"*64,
                    review_only=False, disclosure_hold=False)
    return release_decision(t, **{**settings, **options})


def approved(t):
    decision = decision_for(t, approved=True)
    return Lookup(t, decision=decision, expected_decision_sha256=decision["decision_sha256"])


def number(lookup):
    return lookup.resolve("source-evidence", {"source_name": "Oak"}, "n_rows", **VERSION)


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = _fixtures()
        owner = rows["aggregate-products"][0]
        rows["aggregate-products"].extend(dict(owner, group_value=g) for g in ("recorded", "numeric", "parsed"))
        cls.tables = load(rows)
        cls.meta = catalogue(cls.tables)
        cls.lookup = approved(cls.tables)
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
        lookup = approved(self.sky)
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
        lookup = approved(load(rows))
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


class DecisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean = load(_fixtures())
        rows = _fixtures()
        owner = rows["aggregate-products"][0]
        owner.update(record_count=90, share_of_eligible="0.5625")
        rows["source-populations"][0]["repeated"] = 60
        rows["test-coverage"] = []
        rows["aggregate-products"].extend([
            dict(owner, group_value="recorded", record_count=50, person_count=21, repeated=21,
                 share_of_eligible="0.3125"),
            dict(owner, group_value="missing", record_count=40, person_count=20, repeated=20,
                 share_of_eligible="0.25")
        ])
        cls.held = load(rows)

    def blocked(self, lookup):
        result = number(lookup)
        self.assertEqual(result["decision"], "abstain")
        self.assertIn("next_step", result)
        self.assertNotIn("value", result)
        self.assertIsNone(result["reference"])
        with self.assertRaises(ValueError):
            _ = lookup.rows
        return result

    def test_missing_and_unresolved_decisions_default_to_review_only(self):
        for decision in (None, {}, decision_for(self.clean), {"state": "approved"}):
            with self.subTest(decision=bool(decision)):
                response = self.blocked(Lookup(self.clean, decision=decision))
                self.assertEqual(response["reason"], "release_unresolved")
                meta = describe(self.clean, decision=decision)
                self.assertTrue(meta["review_only"])
                self.assertEqual(meta["release_state"], "unresolved")
                self.assertEqual(meta["use"]["default_retrieval"], "abstain")
                with self.assertRaises(ValueError):
                    ReviewContext.for_private_review(meta["decision"], purpose="verification")

    def test_explicit_decision_preserves_provenance(self):
        decision = decision_for(self.clean, approved=True)
        meta = describe(self.clean, decision=decision, expected_decision_sha256=decision["decision_sha256"])
        self.assertEqual(meta["decision"], decision)
        self.assertFalse(meta["review_only"] or meta["disclosure_hold"])
        self.assertEqual(meta["release_state"], "approved")
        self.assertEqual(meta["use"]["default_retrieval"], "metadata")
        lookup = Lookup(self.clean, decision=meta["decision"], expected_decision_sha256=decision["decision_sha256"])
        result = number(lookup)
        self.assertEqual(result["decision"], "resolved")
        self.assertEqual(result["release_decision"], decision)
        self.assertIsNone(result["review_purpose"])
        self.assertFalse(result["study_join_authorised"] or result["sum_people"])
        self.assertEqual(result["reference"]["key"], {"source_name": "Oak"})

    def test_self_declared_approval_gives_no_access(self):
        record = decision_for(self.clean, approved=True)
        for pin in (None, "wrong", "c"*64):
            ordinary = Lookup(self.clean, decision=record, expected_decision_sha256=pin)
            self.assertEqual(self.blocked(ordinary)["reason"], "release_unresolved")
            meta = describe(self.clean, decision=record, expected_decision_sha256=pin)
            self.assertEqual(meta["release_state"], "unresolved")
            self.assertTrue(meta["review_only"])
            self.assertEqual(meta["use"]["default_retrieval"], "abstain")
        with self.assertRaises(ValueError):
            ReviewContext.for_private_review(record, purpose="verification")

    def test_computed_hold_overrides_false_flags_and_stale_approval(self):
        record = decision_for(self.held)
        self.assertEqual(record["state"], "held")
        self.assertTrue(record["review_only"] and record["disclosure_hold"])
        for candidate in (None, record, decision_for(self.clean, approved=True)):
            result = self.blocked(Lookup(self.held, decision=candidate))
            self.assertTrue(result["review_only"] and result["disclosure_hold"])
            self.assertEqual(result["reason"], "disclosure_hold")
            catalogue = describe(self.held, decision=candidate)
            self.assertTrue(catalogue["disclosure_hold"] and catalogue["review_only"])
            self.assertEqual(catalogue["use"]["default_retrieval"], "abstain")
        with self.assertRaises(ValueError):
            decision_for(self.held, approved=True)
        with self.assertRaises(ValueError):
            decision_for(self.clean, approved=True, disclosure_hold=True)
        with self.assertRaises(ValueError):
            decision_for(self.clean, approved=True, review_only=True)

    def test_review_context_is_explicit_purpose_and_candidate_bound(self):
        for t, record in ((self.held, decision_for(self.held)),
                          (self.clean, decision_for(self.clean, disclosure_hold=True)),
                          (self.clean, decision_for(self.clean, review_only=True))):
            self.blocked(Lookup(t, decision=record))
            for bad in (True, "review", {"purpose": "verification"}):
                self.blocked(Lookup(t, decision=record, review_context=bad))
            with self.assertRaises(ValueError):
                ReviewContext.for_private_review(record, purpose="study_join")
            review = ReviewContext.for_private_review(record, purpose="verification")
            lookup = Lookup(t, decision=record, review_context=review)
            result = number(lookup)
            self.assertEqual(result["decision"], "resolved")
            self.assertEqual(result["release_decision"], record)
            self.assertTrue(result["review_only"])
            self.assertEqual(result["disclosure_hold"], record["disclosure_hold"])
            self.assertEqual(result["review_purpose"], "verification")
            refused = lookup.resolve("relationship-coverage", {"pair": "comparison"}, "shared",
                                     purpose="study_join", **VERSION)
            self.assertEqual(refused["reason"], "unsupported_use")
            self.assertTrue(refused["review_only"])
            stale = decision_for(t, revision="earlier", review_only=True)
            self.blocked(Lookup(t, decision=stale, review_context=review))
            self.blocked(Lookup(t, decision=record, review_context=review,
                                expected_decision_sha256=stale["decision_sha256"]))

    def test_stale_evidence_invalidates_decision_even_with_same_keys_and_manifest(self):
        record = decision_for(self.clean, approved=True)
        for table, field in (("source-evidence", "n_rows"), ("aggregate-products", "record_count"),
                             ("npu_display_dictionary", "label")):
            data = deepcopy(self.clean)
            data[table][0][field] = "changed"
            self.blocked(Lookup(data, decision=record, expected_decision_sha256=record["decision_sha256"]))
        newer = decision_for(self.clean, revision="new", approved=True)
        self.blocked(Lookup(self.clean, decision=record, expected_decision_sha256=newer["decision_sha256"]))

    def test_invalid_decision_cannot_grant_access(self):
        record = decision_for(self.clean, approved=True)
        for field in record:
            stale = dict(record)
            stale.pop(field)
            self.blocked(Lookup(self.clean, decision=stale, expected_decision_sha256=record["decision_sha256"]))
        for key, value in (("review_only", 0), ("disclosure_hold", 0), ("version", True),
                           ("state", "unresolved"), ("unexpected", True), ("input_sha256", "d"*64),
                           ("profile_sha256", "e"*64), ("decision_sha256", "f"*64), ("revision", "other")):
            self.blocked(Lookup(self.clean, decision={**record, key: value},
                                expected_decision_sha256=record["decision_sha256"]))
        with self.assertRaises(ValueError):
            decision_for(self.clean, approved=1)
        with self.assertRaises(ValueError):
            decision_for(self.clean, input_sha256="missing")

    def test_snapshot_isolated_from_reused_input_and_response(self):
        data = deepcopy(self.clean)
        lookup = approved(data)
        before = number(lookup)
        data["source-evidence"][0]["n_rows"] = "changed"
        before["release_decision"]["state"] = "changed"
        self.assertEqual(number(lookup)["value"], self.clean["source-evidence"][0]["n_rows"])
        self.assertEqual(number(lookup)["release_state"], "approved")
        with self.assertRaises(TypeError):
            lookup.rows["source-evidence"][("Oak",)]["n_rows"] = "changed"


if __name__ == "__main__":
    unittest.main()
