"""Fictional registry person counts versus released source-record support."""
import json
from pathlib import Path
import tempfile
import unittest

from test_build import build, package, sample, _fixtures
from test_contract import Lookup, VERSION, decision_for, load
from screened import validate as validation


REGISTRY = "registry_field_summaries"
KEY = dict(table_name="oak", source_column="Flag")
ACCEPT = (("accept", "unresolved"), ("accept", "review_only"))
HOLD = (("reject", "Disclosure review required before release"), ("held", "held"))


def reject(reason):
    return (("reject", reason),) * 2


ROWS = reject("Insufficient available field records for registry values")
REPEATS = reject("Insufficient repeated people for registry conflicts")
MISSING = reject("Insufficient missing field records for registry values")
POLICY = reject("Invalid registry missingness policy")


def registry(available=60, kind="text", *, records=100, repeats=0, conflicts=0, unknown=0, bad_sum=False):
    rows = _fixtures()
    # Keep the independent descriptor, but no encoding products for a published summary.
    rows["aggregate-products"] = rows["aggregate-products"][:1]
    rows["collection-outcomes"][1].update(previous="published", screen="withheld", denominator="whole_source")
    rows["source-populations"][1].update(records=records, eligible=records, excluded=0, people=100,
                                         repeated=repeats, denominator="whole_source")
    rows["measurement-operations"][1].update(eligible_records=records, excluded_records=0,
        distinct_people=100, coverage_pct=100, denominator="whole_source")
    rows["atlas_temporal_coverage"][1]["n_rows"] = records
    src, field = rows["source-evidence"][1], rows["field-evidence"][-1]
    for row in (src, field):
        row.update(n_rows=records, key_status="direct_whole_source_aggregate_counts_only")
    src["counted_rows"] = records
    field.update(column_type=kind, n_available=available, pct_available=100*available/records,
        n_missing=records-available, pct_missing=100*(records-available)/records, release_status="published",
        registry_summary_status="published", distribution_denominator="n_valid_people_with_one_unambiguous_recognised_value")
    codes = ("1", "2") if kind == "integer" else ("amber", "green")
    rows[REGISTRY][0].update(n_valid=60, denominator_n=100, n_missing=40-conflicts-unknown,
        n_unrecognised=unknown, n_conflicting=conflicts, publication_status="published",
        summary_status="published", data_status="usable_values",
        category_counts_json=json.dumps([dict(code=codes[0], n=15), dict(code=codes[1], n=40 if bad_sum else 45)]))
    return rows


def reviewed(rows):
    """A fictional independent pin for the SQL NULL-only primary policy."""
    for row in rows["source-evidence"][1], rows["field-evidence"][-1]:
        row.update(profile_mode="summary", record_scope="source_rows")
    rows[REGISTRY][0].update(policy_version="registry-summary-v2", policy_checksum="d"*64,
                             summary_method="complete_reviewed_recorded_codes")
    return dict(version="registry-v2-sql-null-v1", software_sha256="a"*64, configuration_sha256="b"*64,
                fields=[dict(KEY, column_type="integer", policy_checksum="d"*64)])


def withheld(rows, *, summary=False):
    field = rows["field-evidence"][-1]
    if summary:
        rows[REGISTRY][0].update(denominator_n="", n_valid="", n_missing="", n_unrecognised="",
            n_conflicting="", data_status="unknown", publication_status="withheld_privacy",
            summary_status="withheld_privacy", category_counts_json="[]")
        field.update(release_status="withheld_privacy", registry_summary_status="withheld_privacy",
            registry_denominator="person_denominator_not_released", distribution_denominator="distribution_not_released")
        rows["collection-outcomes"][1]["previous"] = "withheld_privacy"
    else:
        field.update(availability_privacy_status="withheld_small_complementary_cells",
                     n_available="", pct_available="", n_missing="", pct_missing="")
    return rows


def linked(route="direct"):
    rows = registry(0)
    for row in rows["source-evidence"][1], rows["field-evidence"][-1]:
        row.update(key_status=route+"_linked_only_aggregate_counts_only")
    rows["source-populations"][1].update(route=route, eligible=80, excluded=20, people=80, denominator="linked_only")
    rows["measurement-operations"][1].update(key_route=route, eligible_records=80, excluded_records=20,
        distinct_people=80, coverage_pct=80, denominator="linked_only")
    rows["collection-outcomes"][1]["denominator"] = "linked_only"
    return rows


def cases():
    for kind in ("text", "integer"):
        for label, available, conflicts, bad, expected in (
                ("exact", 60, 0, False, ACCEPT), ("zero", 0, 0, False, ROWS),
                ("short", 55, 0, False, ROWS), ("no repeats", 80, 10, False, REPEATS),
                ("unknown tokens", 100, 0, False, ACCEPT),
                ("bad distribution", 60, 0, True, reject("Invalid registry distribution denominator"))):
            yield kind+" "+label, registry(available, kind, conflicts=conflicts, bad_sum=bad), expected, None
    for available, expected in ((80, ACCEPT), (75, ROWS)):
        yield f"repeats {available}", registry(available, records=110, repeats=10, conflicts=10), expected, None
    for available, expected in ((70, ACCEPT), (65, ROWS)):
        yield f"unknown {available}", registry(available, unknown=10), expected, None
    yield "non scalar", registry(0, "integer[]"), ACCEPT, None
    yield "unknown type", registry(0, ""), ACCEPT, None
    yield "linked only", linked(), ACCEPT, None
    yield "indirect", linked("indirect"), ACCEPT, None
    rows = registry(0)
    rows["source-populations"].pop()
    rows["measurement-operations"][1].update(eligible_records="", excluded_records="", distinct_people="", coverage_pct="")
    yield "no population", rows, ACCEPT, None
    rows = registry()
    rows[REGISTRY][0].update(denominator_n=90, n_missing=30)
    yield "wrong population", rows, reject("Registry denominator mismatch"), None
    rows = registry()
    rows["source-populations"][1]["build_id"] = "other"
    yield "mixed snapshots", rows, reject("Unexpected row version in source-populations"), None
    rows = registry()
    rows[REGISTRY][0]["source_column"] = "flag"
    yield "wrong field", rows, reject("Definition coverage mismatch"), None
    yield "hidden availability", withheld(registry()), ACCEPT, None
    yield "hidden availability conflict", withheld(registry(conflicts=10)), REPEATS, None
    yield "hidden assessment", withheld(registry(0), summary=True), ACCEPT, None
    rows = registry(55)
    rows[REGISTRY][0].update(n_valid=0, n_unrecognised=60, summary_status="no_usable_values",
        data_status="no_usable_values", publication_status="not_applicable", category_counts_json="[]")
    rows["field-evidence"][-1].update(registry_summary_status="no_usable_values",
        release_status="not_applicable", distribution_denominator="distribution_not_released")
    rows["collection-outcomes"][1]["previous"] = "no_usable_values"
    yield "unrecognised only nonmissing class", rows, ROWS, None
    rows = registry()
    rows["field-evidence"][-1].update(n_available=99, pct_available=99, n_missing=1, pct_missing=1)
    yield "unsafe complement", rows, reject("Unsafe count or complement"), None
    rows = registry()
    rows["aggregate-products"][0].update(record_count=90, share_of_eligible="0.5625")
    rows["source-populations"][0]["repeated"] = 60
    rows["test-coverage"] = []
    for label, n, p in (("recorded", 50, 21), ("missing", 40, 20)):
        rows["aggregate-products"].append(dict(rows["aggregate-products"][0], group_value=label,
            record_count=n, person_count=p, repeated=p, share_of_eligible=str(n/160)))
    yield "independent disclosure hold", rows, HOLD, None
    for available, expected in ((60, ACCEPT), (100, MISSING), (55, ROWS)):
        rows = registry(available, "integer")
        yield f"matched null policy {available}", rows, expected, reviewed(rows)
    rows = registry(100, "integer")
    reviewed(rows)
    yield "checksum alone", rows, ACCEPT, None
    # With an exact NULL policy, any repeaters beyond the nonmissing
    # population require extra missing rows. Keep the unrelated pair feasible.
    for name, available, expected in (("exact", 120, ACCEPT), ("short", 130, MISSING),
                                       ("unpinned", 130, ACCEPT)):
        rows = registry(available, "integer", records=170, repeats=70)
        rows["relationship-coverage"][0]["cardinality"] = "many_to_many"
        policy = reviewed(rows)
        yield "repeat missing "+name, rows, expected, None if name == "unpinned" else policy
    rows = registry(160, "integer", records=180, repeats=80, unknown=10, conflicts=10)
    rows["relationship-coverage"][0]["cardinality"] = "many_to_many"
    yield "repeat mixed classes", rows, ACCEPT, reviewed(rows)
    for name, available, records, expected in (
            ("exact", 0, 110, ACCEPT), ("recorded", 10, 110, MISSING),
            ("spare rows", 10, 120, MISSING), ("unpinned", 10, 110, ACCEPT)):
        rows = registry(available, "integer", records=records, repeats=10)
        rows[REGISTRY][0].update(n_valid=0, n_missing=100, summary_status="all_missing",
            data_status="all_missing", publication_status="not_applicable", category_counts_json="[]")
        rows["field-evidence"][-1].update(registry_summary_status="all_missing",
            release_status="not_applicable", distribution_denominator="distribution_not_released")
        rows["collection-outcomes"][1]["previous"] = "all_missing"
        policy = reviewed(rows)
        yield "all missing "+name, rows, expected, None if name == "unpinned" else policy
    for prop in ("version", "software_sha256", "configuration_sha256", "source_column", "policy_checksum"):
        rows = registry(60, "integer")
        policy = reviewed(rows)
        item = policy if prop in policy else policy["fields"][0]
        item[prop] = "e"*64 if prop.endswith(("sha256", "checksum")) else "other"
        yield "stale "+prop, rows, POLICY, policy
    rows = registry()
    policy = reviewed(rows)
    policy["fields"][0]["column_type"] = "text"
    yield "different trim", rows, POLICY, policy


def expect():
    return {"registry "+name: (ordinary[0], private[0]) for name, _, (ordinary, private), _ in cases()}


def configure(args, rows, policy):
    config = json.loads(args["settings"].read_bytes())
    if policy is not None:
        config["registry_missing_policy"] = policy
    field, summary = rows["field-evidence"][-1], rows[REGISTRY][0]
    if field["column_type"] == "integer":
        config["vocabulary"]["category"] = ["1", "2"]
    if summary["summary_status"] == "published" and summary["source_column"] == "Flag" and field["n_available"] != "":
        slots = {"records": dict(product="field-evidence", key=dict(source_name="oak", column_name="Flag"),
                                 column="n_available"),
                 "valid": dict(product=REGISTRY, key=KEY, column="n_valid"),
                 "conflicts": dict(product=REGISTRY, key=KEY, column="n_conflicting")}
        draft = dict(id="forms", tab="Forms", heading="Check forms", kind="evidence",
                     slots=list(slots), editorial="Review definitions.",
                     links=[dict(label="Field", source="oak", field="Flag")])
        step = build.compile_step(rows, draft, slots)
        config["guides"] = [dict(key="plan", title="Grove", question="Which forms?", schema=2, steps=[step])]
    args["settings"].write_text(package.encode(config), encoding="utf-8")
    args["config_sha256"] = package.digest(args["settings"])


def decisions(rows, policy):
    with tempfile.TemporaryDirectory() as work:
        args = sample(Path(work)/"demo", rows)
        configure(args, rows, policy)
        results = []
        for review in (False, True):
            output = args["output"] = Path(work)/("private" if review else "ordinary")
            try:
                pin = build.build(**args, review_only=review)
            except ValueError as exc:
                if output.exists() or any(Path(work).glob(".reader-*")):
                    raise AssertionError("Rejected input left partial output") from exc
                results.append(("reject", str(exc)))
                continue
            manifest = package.verify_tree(output, pin=pin)
            state = manifest["release_state"]
            catalogue = json.loads((output/"catalogue.json").read_bytes())
            if manifest["review_only"] is not True or catalogue["use"]["default_retrieval"] != "abstain":
                raise AssertionError("Unexpected permission for synthetic content")
            results.append(("held" if state == "held" else "accept", state))
        return tuple(results)


def paired():
    entries = []
    for name, rows, expected, policy in cases():
        actual = decisions(rows, policy)
        if actual != expected:
            raise AssertionError("Wrong registry decision or reason for "+name)
        entries.append(dict(id="registry "+name, ordinary=actual[0][0], private=actual[1][0]))
    return entries


class RegistryCapacity(unittest.TestCase):
    def test_build_verdict_reasons_and_rollback(self):
        self.assertEqual(len(expect()), 48)
        for name, rows, expected, policy in cases():
            with self.subTest(case=name):
                self.assertEqual(decisions(rows, policy), expected)

    def test_missingness_needs_independent_proof(self):
        rows = registry(100)
        for value in (rows, linked(), linked("indirect"), registry(0, "array")):
            t = load(value)
            self.assertEqual(validation.registry_support(t[REGISTRY][0], t["field-evidence"][-1],
                             t["source-populations"][1], None), "unresolved")

    def test_withheld_evidence_is_never_zero(self):
        for summary in (False, True):
            t = load(withheld(registry(), summary=summary))
            self.assertEqual(validation.registry_support(t[REGISTRY][0], t["field-evidence"][-1],
                             t["source-populations"][1], None), "not_released")

    def test_repeated_rows_do_not_define_missing_people(self):
        rows = registry(60, "integer", records=110, repeats=10)
        policy = reviewed(rows)
        self.assertEqual(decisions(rows, policy), ACCEPT)

    def test_more_conflicts_than_repeaters_with_spare_records(self):
        rows = registry(100, records=120, repeats=10, conflicts=15)
        self.assertEqual(decisions(rows, None), REPEATS)

    def test_no_bypass_by_new_decision_on_changed_evidence(self):
        t = load(registry())
        t["field-evidence"][-1].update(n_available="55", n_missing="45", pct_available="55", pct_missing="45")
        with self.assertRaisesRegex(ValueError, "Insufficient available"):
            decision_for(t, approved=True)

    def test_bound_citations_and_default_abstention(self):
        rows = registry(80, records=110, repeats=10, conflicts=10)
        t = load(rows)
        response = Lookup(t).resolve(REGISTRY, KEY, "n_valid", **VERSION)
        self.assertEqual(response["decision"], "abstain")
        self.assertNotIn("value", response)
        with tempfile.TemporaryDirectory() as work:
            args = sample(Path(work)/"demo", rows)
            configure(args, rows, None)
            pin = build.build(**args, review_only=True)
            package.verify_tree(args["output"], pin=pin)
            payload = (args["output"]/"parts/guides.js").read_text(encoding="utf-8")
            guide = json.loads(payload.removeprefix("window.evidencePart(").removesuffix(");\n"))[2][0]
            step = guide["steps"][0]
            self.assertEqual(step["body"].splitlines(), [
                "oak.Flag is available in 80 of 110 stored records, including repeats.",
                "oak.Flag · 60 of 100 distinct assessed people had a recognised value.",
                "oak.Flag · 10 of 100 distinct assessed people had conflicting values."])
            self.assertEqual([x.split(" · ")[:4] for x in step["citations"]], [
                ["field-evidence.csv", "oak / Flag", "n_available", "stored_source_rows_including_repeats"],
                ["registry_field_summaries.csv", "oak / Flag", "n_valid", "denominator_n"],
                ["registry_field_summaries.csv", "oak / Flag", "n_conflicting", "denominator_n"]])


if __name__ == "__main__":
    unittest.main()
