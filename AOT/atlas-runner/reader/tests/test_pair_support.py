"""Fictional eight-cell producer oracle, package decisions and lookup checks."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from test_build import build, sample
from test_contract import Lookup, ReviewContext, VERSION, decision_for, load
from test_interop import comparison
from test_validate import _fixtures
from screened.validate import _PairSide, _pair_feasible


LABELS = ("no_matches", "one_to_one", "many_to_one", "one_to_many", "mixed_direction", "many_to_many")


def oracle(left, right, shared, k):
    """Exhaust small invented integer tables independently of the cut test."""
    nl, low_l, high_l = left
    nr, low_r, high_r = right
    possible = set()
    for l in range(low_l, high_l + 1):
        for r in range(low_r, high_r + 1):
            for outside_l in range(min(l, nl - shared) + 1):
                ll = l - outside_l
                for outside_r in range(min(r, nr - shared) + 1):
                    rr = r - outside_r
                    for both in range(min(ll, rr) + 1):
                        cells = (nl - shared - outside_l, outside_l, nr - shared - outside_r, outside_r,
                                 shared - ll - rr + both, ll - both, rr - both, both)
                        if not all(c == 0 or c >= k for c in cells):
                            continue
                        if not shared:
                            possible.add("no_matches")
                        elif both:
                            possible.add("many_to_many")
                        elif ll and rr:
                            possible.add("mixed_direction")
                        elif ll:
                            possible.add("many_to_one")
                        elif rr:
                            possible.add("one_to_many")
                        else:
                            possible.add("one_to_one")
    return possible


def pair(label, shared=40, left_repeats=40):
    data = comparison()
    data["source-populations"][0]["repeated"] = left_repeats
    data["relationship-coverage"][0].update(
        cardinality=label, shared=shared, only_left=80-shared, only_right=80-shared,
        coverage_left=str(shared/80), coverage_right=str(shared/80))
    return data


def terminal(route, permission):
    data = comparison()
    for name in ("resource-pairs", "relationship-evidence"):
        data[name][0]["route_status"] = route
    data["relationship-evidence"][0]["permitted_use"] = permission
    row = data["relationship-coverage"][0]
    row.update(status=route, cardinality="unassessed")
    for key in ("shared", "people_left", "people_right", "only_left", "only_right",
                "coverage_left", "coverage_right"):
        row[key] = ""
    return data


def lookup(tables):
    decision = decision_for(tables, review_only=True)
    review = ReviewContext.for_private_review(decision, purpose="verification")
    return Lookup(tables, decision=decision, review_context=review)


class PairSupportTests(unittest.TestCase):
    def assert_oracle(self, left, right, shared, k):
        expected = oracle(left, right, shared, k)
        actual = {name for name in LABELS if _pair_feasible(name, shared, _PairSide(*left), _PairSide(*right), k)}
        self.assertEqual(actual, expected, (left, right, shared, k))

    def test_exact_oracle(self):
        # All 438 label and overlap combinations with safe displayed margins.
        for shared in (0, *range(5, 76), 80):
            self.assert_oracle((80, 40, 40), (80, 20, 20), shared, 5)

    def test_interval_oracle(self):
        for left, right in (((12, 0, 12), (15, 0, 5)), ((15, 0, 0), (12, 0, 12)),
                            ((15, 5, 5), (12, 0, 7)), ((12, 0, 12), (15, 10, 10))):
            for shared in (0, 5, 6, 7, 12):
                for k in (5, 6):
                    self.assert_oracle(left, right, shared, k)

    def assert_rejected(self, rows, reason):
        for review in (False, True):
            with self.subTest(review=review), tempfile.TemporaryDirectory() as work:
                options = sample(Path(work)/"sample", rows)
                with self.assertRaisesRegex(ValueError, "^" + reason + "$"):
                    build.build(**options, review_only=review)
                self.assertFalse(options["output"].exists())

    def test_unmatched_singles(self):
        # A nonrepeating matched side forces every repeater on that side
        # to be outside the match. The remaining outside singles need support.
        self.assert_rejected(pair("one_to_one", 39), "Impossible relationship support")
        for label, n in (("one_to_one", 36), ("one_to_many", 36), ("many_to_one", 59)):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "Impossible relationship support"):
                load(pair(label, n))
        for n in (35, 40):
            load(pair("one_to_one", n))

    def test_mixed_direction_and_no_match_endpoints(self):
        self.assert_rejected(pair("mixed_direction", 80, 59), "Impossible relationship support")
        for repeats in (55, 60):
            load(pair("mixed_direction", 80, repeats))
        zero = pair("no_matches", 0)
        load(zero)
        zero["relationship-coverage"][0]["coverage_left"] = "0.000000000001"
        with self.assertRaisesRegex(ValueError, "Inconsistent relationship endpoint"):
            load(zero)

    def test_inverse_pairs_must_agree(self):
        def reverse(label, shared):
            data = pair("many_to_one")
            for name in ("resource-pairs", "relationship-evidence"):
                row = data[name][0]
                data[name].append(dict(row, id="reverse", left=row["right"], right=row["left"]))
            other = pair(label, shared)["relationship-coverage"][0]
            data["relationship-coverage"].append(
                dict(other, pair="reverse", left=other["right"], right=other["left"]))
            return data

        load(reverse("one_to_many", 40))
        for label, shared in (("no_matches", 0), ("one_to_many", 35), ("many_to_many", 40)):
            rows = reverse(label, shared)
            for name in ("resource-pairs", "relationship-evidence", "relationship-coverage"):
                rows[name].reverse()
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "Conflicting reversed relationship"):
                load(rows)

    def test_record_cap_does_not_substitute_linked_people(self):
        data = _fixtures()
        row = data["relationship-coverage"][0]
        load(data)  # 100 stored rows, 80 people in the linked subset, 100 in the pair.
        row.update(people_right=160, only_right=120, coverage_right="0.25")
        self.assert_rejected(data, "Relationship exceeds stored records")
        row.update(people_right=100, only_right=60, coverage_right="0.4", cardinality="many_to_many")
        with self.assertRaisesRegex(ValueError, "Impossible relationship support"):
            load(data)
        row.update(people_right=95, only_right=55, coverage_right=str(40/95))
        load(data)

    def test_permission_requires_exact_route(self):
        for route, correct, wrong in (
                ("requires_bridge", "blocked_missing_bridge", "reviewed_aggregate_check_only"),
                ("needs_review", "reviewed_aggregate_check_only", "blocked_missing_bridge")):
            with self.subTest(route=route):
                self.assert_rejected(terminal(route, "study_join_authorised"), "Unsupported relationship use")
                tables = load(terminal(route, correct))
                for value in (wrong, "", "study_join_authorised"):
                    changed = deepcopy(tables)
                    changed["relationship-evidence"][0]["permitted_use"] = value
                    with self.assertRaises(ValueError):
                        lookup(changed)
                with self.assertRaisesRegex(ValueError, "Unsupported relationship use"):
                    load(terminal(route, wrong))

    def test_literal_is_never_permission(self):
        tables = load(terminal("needs_review", "reviewed_aggregate_check_only"))
        args = ("relationship-evidence", {"id": "comparison"}, "permitted_use")
        self.assertEqual(Lookup(tables).resolve(*args, **VERSION)["decision"], "abstain")
        review = lookup(tables)
        result = review.resolve(*args, **VERSION)
        self.assertEqual(result["context"]["route_status"], "needs_review")
        self.assertEqual(result["context"]["status"], "needs_review")
        self.assertEqual(result["context"]["cardinality"], "unassessed")
        self.assertFalse(result["study_join_authorised"])
        self.assertEqual(review.resolve(*args, purpose="study_join", **VERSION)["decision"], "abstain")
        self.assertEqual(review.resolve("relationship-coverage", {"pair": "comparison"}, "shared",
                                        **VERSION)["decision"], "abstain")

    def test_changed_margins_cannot_be_rebound(self):
        tables = load(pair("one_to_one", 40))
        tables["relationship-coverage"][0].update(
            shared="39", only_left="41", only_right="41", coverage_left="0.4875", coverage_right="0.4875")
        with self.assertRaisesRegex(ValueError, "Impossible relationship support"):
            lookup(tables)


if __name__ == "__main__":
    unittest.main()
