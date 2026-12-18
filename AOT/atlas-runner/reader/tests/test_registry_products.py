"""Synthetic same-field record partitions versus reviewed registry populations."""
import json
import unittest

from test_registry_capacity import ACCEPT, HOLD, POLICY, REGISTRY, decisions, linked, registry, reject, reviewed


INVALID = reject("Impossible joint population support")


def add_partition(rows, module, bins, column="Flag"):
    """Create an independent v1 job. Each bin supplies rows, people, repeaters."""
    jobs = rows["collection-outcomes"]
    job = dict(jobs[1], module=module, field=column, id="bucket-" + module, previous="additional",
               comparison="additional", review="diagnostic_only", basis="descriptive_shape_only",
               unit_decision="unverified" if module == "micro_result" else "not_applicable",
               screen="screened")
    jobs.append(job)
    eligible = rows["source-populations"][1]["eligible"]
    products = rows["aggregate-products"]
    for label, (n, p, r) in bins.items():
        products.append(dict(products[0], id=job["id"], scope=job["denominator"], descriptor="all",
                             group_value=label, record_count=n, person_count=p, repeated=r,
                             share_of_eligible=n/eligible, terminology="not_applicable", local_group="not_applicable"))


def census(module="repeated_form", repeats=0, first=15, column="Flag"):
    # 60 people with one recorded value each. Move some within-bin repeats
    # to the recorded side without changing the total number of records.
    rows = registry(60, "integer", records=110, repeats=10)
    proof = reviewed(rows)
    bins = {"missing": (50, 40 + repeats, 10 - repeats)}
    if module == "repeated_form":
        bins.update(one=(first, first, 0), two_to_four=(60 - first, 60 - first - repeats, repeats))
    else:
        bins.update(parsed=(60, 60 - repeats, repeats))
    add_partition(rows, module, bins, column)
    return rows, proof


def mixed(overlap):
    # The ten conflicting people occupy both recorded bins. Of the 30
    # entirely missing people, 20 repeat. Other missing members are mixed.
    rows = registry(120, "integer", records=170 + 2 * overlap, repeats=50, conflicts=10)
    proof = reviewed(rows)
    add_partition(rows, "repeated_form", {
        "one": (45, 25, 20), "two_to_four": (75, 55, 20),
        "missing": (50 + 2 * overlap, 30 + overlap, 20 + overlap)})
    return rows, proof


def _cases():
    for module in ("micro_result", "repeated_form"):
        for repeats in (0, 5, 10):
            yield f"union {module} {repeats}", *census(module, repeats), INVALID if repeats else ACCEPT
    # A v1 producer cannot publish 1–4 nonexclusive members of a bin.
    for overlap in (0, 1, 4, 5):
        yield f"producer {overlap}", *mixed(overlap), INVALID if 0 < overlap < 5 else ACCEPT
    rows, proof = mixed(5)
    rows[REGISTRY][0]["minimum_cell_count"] = 10
    yield "stricter floor", rows, proof, HOLD
    for first in (15, 20):
        rows, proof = census(first=first)
        yield f"unmapped {first}", rows, proof, ACCEPT
        for coding in ("canonical-integer-v1", "other"):
            pin = dict(proof, fields=[dict(proof["fields"][0], repeated_form_coding=coding)])
            if coding == "other":
                yield f"unknown coding {first}", rows, pin, POLICY
            else:
                yield f"coding {first}", rows, pin, INVALID if first == 20 else ACCEPT

    rows, proof = mixed(5)
    proof["fields"][0]["repeated_form_coding"] = "canonical-integer-v1"
    yield "conflicts", rows, proof, ACCEPT
    rows, proof = census("micro_result")
    proof["fields"][0]["repeated_form_coding"] = "canonical-integer-v1"
    yield "wrong module", rows, proof, POLICY
    rows, _ = census(repeats=5)
    yield "independent parser", rows, None, ACCEPT
    rows, proof = census(repeats=5, column="FlagOther")
    rows["source-evidence"][1]["n_cols"] = 2
    rows["field-evidence"].insert(-1, dict(rows["field-evidence"][-1],
        column_name="FlagOther", registry_summary_status="", registry_denominator="",
        distribution_denominator="", release_status="not_applicable"))
    yield "independent field", rows, proof, ACCEPT
    rows = linked()
    add_partition(rows, "micro_result", {"missing": (80, 80, 0)})
    yield "independent subset", rows, None, ACCEPT
    rows, proof = census()
    rows["aggregate-products"].pop()
    yield "partial rows", rows, proof, reject("Incomplete record partition")
    rows, proof = census()
    rows["collection-outcomes"][-1]["screen"] = "partial"
    yield "partial job", rows, proof, reject("Unexpected partial release")
    for reverse in (False, True):
        rows, proof = census(first=20)
        proof["fields"][0]["repeated_form_coding"] = "canonical-integer-v1"
        rows["source-populations"][0]["repeated"] = 60
        rows["test-coverage"] = []
        rows["aggregate-products"][0].update(record_count=148, person_count=70,
                                               repeated=60, share_of_eligible="0.925")
        if reverse:
            rows["aggregate-products"].reverse()
            rows["collection-outcomes"].reverse()
        yield f"precedence {int(reverse)}", rows, proof, INVALID


def products_expect():
    return {"products " + name: (ordinary[0], private[0]) for name, _, _, (ordinary, private) in _cases()}


def products_paired():
    entries = []
    for name, rows, proof, expected in _cases():
        actual = decisions(rows, proof)
        if actual != expected:
            raise AssertionError("Wrong product decision or reason for " + name)
        entries.append(dict(id="products " + name, ordinary=actual[0][0], private=actual[1][0]))
    return entries


class RegistryProductTests(unittest.TestCase):
    def test_paired_inventory(self):
        expected = products_expect()
        self.assertEqual(len(expected), 26)
        self.assertEqual(expected["products producer 1"], ("reject", "reject"))
        self.assertEqual(expected["products stricter floor"], ("reject", "held"))
        self.assertEqual(expected["products coding 15"], ("accept", "accept"))

    def verify(self, *prefixes):
        seen = set()
        for name, rows, proof, expected in _cases():
            if name.split()[0] in prefixes:
                with self.subTest(case=name):
                    self.assertEqual(decisions(rows, proof), expected)
                    seen.add(name.split()[0])
        self.assertEqual(seen, set(prefixes))

    def test_recorded_union_cannot_fit(self):
        self.verify("union")

    def test_published_missing_group_must_pass_producer_exclusivity_screen(self):
        self.verify("producer")

    def test_higher_registry_floor_requires_hold_after_producer_screen(self):
        self.verify("stricter")

    def test_canonical_integer_crosswalk_is_a_separate_setting(self):
        self.verify("unmapped", "unknown", "coding")

    def test_one_canonical_value_per_person_despite_repeat_records(self):
        # Five people return with the same code. Every recorded person
        # has one recognised canonical value and belongs to one bin.
        for first in (15, 20):
            with self.subTest(first=first):
                rows = registry(65, "integer", records=115, repeats=15)
                proof = reviewed(rows)
                add_partition(rows, "repeated_form", {
                    "missing": (50, 40, 10), "one": (first, first, 0),
                    "two_to_four": (65 - first, 60 - first, 5)})
                self.assertEqual(decisions(rows, proof), ACCEPT)
                proof["fields"][0]["repeated_form_coding"] = "canonical-integer-v1"
                self.assertEqual(decisions(rows, proof), INVALID if first == 20 else ACCEPT)

    def test_people_with_conflicts_are_not_category_record_totals(self):
        self.verify("conflicts")

    def test_conflicts_cannot_hide_a_contradictory_recognised_category(self):
        # 25 distinct people in 'one', of whom at most ten can conflict.
        # Neither 30 nor ten recognised code-1 people can fit that margin.
        for first in (10, 30):
            with self.subTest(first=first):
                rows, proof = mixed(5)
                rows[REGISTRY][0]["category_counts_json"] = json.dumps([
                    dict(code="1", n=first), dict(code="2", n=60 - first)])
                self.assertEqual(decisions(rows, proof), ACCEPT)
                proof["fields"][0]["repeated_form_coding"] = "canonical-integer-v1"
                self.assertEqual(decisions(rows, proof), INVALID)

    def test_only_a_proven_crosswalk_can_reveal_a_small_unrecognised_group(self):
        for extra in (0, 1, 4, 5):
            with self.subTest(extra=extra):
                rows = registry(70, "integer", records=110, repeats=10, unknown=10)
                proof = reviewed(rows)
                add_partition(rows, "repeated_form", {
                    "missing": (40, 30, 10), "one": (15, 15, 0),
                    "two_to_four": (45 + extra, 45 + extra, 0),
                    "five_plus": (10 - extra, 10 - extra, 0)})
                self.assertEqual(decisions(rows, proof), ACCEPT)
                proof["fields"][0]["repeated_form_coding"] = "canonical-integer-v1"
                self.assertEqual(decisions(rows, proof), HOLD if 0 < extra < 5 else ACCEPT)

    def test_crosswalk_cannot_bind_a_different_module(self):
        self.verify("wrong")

    def test_distinct_and_unreviewed_scopes(self):
        self.verify("independent")

    def test_incomplete_partition_never_establishes_a_union(self):
        self.verify("partial")

    def test_invalid_pair_dominates_hold_regardless_of_group_order(self):
        self.verify("precedence")


if __name__ == "__main__":
    unittest.main()
