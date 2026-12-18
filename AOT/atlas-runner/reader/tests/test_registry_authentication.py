"""Incomplete, stale or relabelled registry proof cannot authorise retrieval."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_registry_capacity import ACCEPT, REGISTRY, decisions, registry, reviewed, withheld, reject
from test_validate import validate, make_site
from test_contract import decision_for
from test_build import build, sample
import json


NUMERIC = "fixed_bands_midpoint_mean_nearest_rank_intervals"


def numeric():
    rows = withheld(registry(), summary=True)
    reviewed(rows)
    state = "needs_unit_evidence"
    rows[REGISTRY][0].update(kind="numeric", summary_method=NUMERIC, publication_status=state,
                             summary_status=state)
    rows["field-evidence"][-1].update(registry_summary_status=state, release_status=state)
    rows["collection-outcomes"][1].update(previous=state, unit_decision="requires_source_evidence")
    return rows


def absent(rows):
    if rows[REGISTRY][0]["kind"] == "categorical":
        reviewed(rows)
    rows["collection-outcomes"].append(dict(rows["collection-outcomes"][1], id="placeholder",
        field="Absent", state="field_absent", screen="unavailable", review="exact_identity_unresolved",
        previous="field_absent", unit_decision="not_applicable"))
    rows[REGISTRY].append(dict(rows[REGISTRY][0], source_column="Absent", data_status="unknown",
        summary_status="field_absent", collection_status="field_absent", publication_status="not_applicable",
        kind="categorical", summary_method="complete_reviewed_recorded_codes", category_counts_json="[]",
        denominator_n="", n_valid="", n_missing="", n_conflicting="", n_unrecognised=""))
    rows["registry-definition-review"].append(dict(rows["registry-definition-review"][0],
        source_column="Absent", definition_status="exact_identity_unresolved"))
    return rows


def matrix():
    yield "numeric withheld", numeric(), ACCEPT
    for change in (dict(kind="categorical",summary_method="complete_reviewed_recorded_codes"),
                   dict(summary_method="complete_reviewed_recorded_codes"),
                   dict(policy_version="v0"), dict(policy_checksum="a"*63), dict(policy_checksum="")):
        rows = numeric()
        rows[REGISTRY][0].update(change)
        if "kind" in change:
            rows["collection-outcomes"][1]["unit_decision"] = "not_applicable"
        yield "numeric "+next(iter(change))+" "+str(len(next(iter(change.values())))), rows, reject("Invalid registry contract")
    rows = registry()
    reviewed(rows)
    rows[REGISTRY][0]["summary_method"] = NUMERIC
    yield "categorical wrong method", rows, reject("Invalid registry contract")
    for reverse in (False, True):
        # A forced small complement exists independently of a malformed absent row.
        rows = registry(78, records=110, repeats=10, conflicts=9)
        reviewed(rows)
        absent(rows)
        rows[REGISTRY][1]["policy_version"] = "stale"
        if reverse:
            for name in (REGISTRY, "registry-definition-review", "collection-outcomes"):
                rows[name].reverse()
        yield "invalid before risk "+str(reverse), rows, reject("Invalid registry contract")


class RegistryAuthentication(unittest.TestCase):
    def test_same_producer_policy_and_mapping_in_all_rows(self):
        for where,change in (("absent",{"policy_checksum":"e"*64}),
                             ("summary",{"mapping_status":"clinically_verified"}),
                             ("field",{"registry_mapping_status":"local_reviewed_recognition"})):
            rows = absent(registry())
            target = {"absent":rows[REGISTRY][1],"summary":rows[REGISTRY][0],
                      "field":rows["field-evidence"][-1]}[where]
            target.update(change)
            with self.subTest(where=where):
                self.assertEqual(decisions(rows,None),reject("Invalid registry contract"))

    def test_paired_validation(self):
        for label, rows, expected in matrix():
            with self.subTest(case=label):
                self.assertEqual(decisions(rows, None), expected)

    def test_no_values_or_mixed_does_not_remove_authentication(self):
        for rows in [numeric(), absent(numeric()), absent(registry())]:
            with self.subTest(size=len(rows[REGISTRY])), TemporaryDirectory() as work:
                contents = Path(work)/"stage"
                make_site(contents, rows)
                unbound = validate(contents)
                for mode in [dict(approved=True),dict(review_only=True)]:
                    with self.assertRaisesRegex(ValueError, "Missing authenticated"):
                        decision_for(unbound, **mode)

    def test_standalone_validation_cannot_bind_arbitrary_pins(self):
        with TemporaryDirectory() as work:
            folder = Path(work)/"untrusted"
            make_site(folder, numeric())
            with self.assertRaises((ValueError,TypeError)):
                unbound = validate(folder, _archive="a"*64, _profiles=("b"*64,))
                decision_for(unbound, approved=True)

    def test_verified_numeric_settings_bind_before_approval(self):
        with TemporaryDirectory() as work:
            args = sample(Path(work)/"demo", numeric())
            cfg = json.loads(args["settings"].read_bytes())
            tables = build._read_inputs(args["archive"], args["input_sha256"], cfg, Path(work)/"decoded")
            record = decision_for(tables, review_only=True, input_sha256=args["input_sha256"],
                                  profile_sha256=args["config_sha256"])
            self.assertEqual(record["state"], "review_only")
            with self.assertRaises(ValueError):
                decision_for(tables, approved=True, input_sha256=args["input_sha256"], profile_sha256="b"*64)


if __name__ == "__main__":
    unittest.main()
