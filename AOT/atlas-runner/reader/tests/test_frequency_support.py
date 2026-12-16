"""Independent finite frequency oracle and full fictional reader decisions."""
from pathlib import Path
import tempfile
import unittest

from test_build import build, package, sample
from test_contract import decision_for, load
from test_interop import band
from screened.validate import _frequency_risk


def observed(records, people, k, name="2_to_4"):
    return _frequency_risk(dict(record_count=records, person_count=people, group_value=name), k)


def finite_worlds(people, k):
    """Enumerate invented populations once, independently of the reader inequalities."""
    possible = set()
    for twice in range(people + 1):
        for three in range(people - twice + 1):
            four = people - twice - three
            if all(size == 0 or size >= k for size in (twice, three, four)):
                possible.add(2 * twice + 3 * three + 4 * four)
    return possible


class FrequencyTests(unittest.TestCase):
    def test_all_bounded_margins(self):
        for k in (5, 6, 9):
            count = 0
            for people in range(k, 31):
                safe = finite_worlds(people, k)
                for n in range(2 * people, 4 * people + 1):
                    self.assertEqual(observed(n, people, k), n not in safe, (k, n, people))
                    count += 1
            if k == 5:
                self.assertEqual(count, 936)

    def test_open_band_minimum_and_above_minimum(self):
        for k in (5, 7):
            for people in range(k, 25):
                for extra in range(0, 40):
                    # Only the minimum and its complement are distinguished.
                    safe = any((above == 0) == (extra == 0) and
                               (above == 0 or above >= k) and
                               (people == above or people - above >= k)
                               for above in range(min(people, extra) + 1))
                    self.assertEqual(observed(5*people + extra, people, k, "5_plus"),
                                     not safe, (people, extra, k))

    def test_large_margins_do_not_expand_people(self):
        people = 10 ** 12
        self.assertTrue(observed(4 * people - 1, people, 5))
        self.assertFalse(observed(3 * people, people, 5))
        self.assertFalse(observed(7 * people, people, 5, "5_plus"))

    def test_forced_small_subgroups_and_controls(self):
        for people, records in ((6, 17), (6, 19), (7, 19), (7, 20), (7, 22), (7, 23),
                                (8, 23), (8, 25), (6, 18), (7, 21), (8, 24),
                                (10, 25), (10, 35), (9, 26)):
            rows = band("2_to_4", records, people)
            risk = records not in finite_worlds(people, 5)
            with self.subTest(people=people, records=records):
                self.assertEqual(decision_for(load(rows))["disclosure_hold"], risk)
                for review in (False, True):
                    with tempfile.TemporaryDirectory() as work:
                        args = sample(Path(work) / "mock", rows)
                        if risk and not review:
                            with self.assertRaisesRegex(ValueError, "^Disclosure review required before release$"):
                                build.build(**args)
                            self.assertFalse(args["output"].exists())
                            continue
                        pin = build.build(**args, review_only=review)
                        manifest = package.verify_tree(args["output"], pin=pin)
                        self.assertTrue(manifest["review_only"])
                        state = "held" if risk else "review_only" if review else "unresolved"
                        self.assertEqual(manifest["release_state"], state)
                        self.assertEqual(manifest["disclosure_hold"], risk)
                        self.assertFalse((args["output"] / "downloads").exists())


if __name__ == "__main__":
    unittest.main()
