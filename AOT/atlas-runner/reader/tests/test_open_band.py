"""Fictional frequency margins. Never enumerate people in the reader."""
from pathlib import Path
import tempfile
import unittest

from test_build import build, package, sample
from test_contract import Lookup, VERSION, key_for, load
from test_frequency_support import observed
from test_interop import band


def possible(people, extra, threshold):
    """Independent finite oracle indexed by headcount and total above the floor."""
    totals = [set() for _ in range(people + 1)]
    totals[0].add(0)
    for frequency in range(extra // threshold + 1):
        for size in range(people, threshold - 1, -1):
            for amount in range(threshold, size + 1):
                delta = amount * frequency
                totals[size].update(x + delta for x in totals[size - amount] if x + delta <= extra)
    return totals


class OpenBandTests(unittest.TestCase):
    def test_exact_support_oracle(self):
        for k in (5, 6, 7, 9):
            allowed = possible(40, 100, k)
            mismatches = []
            for people in range(k, 41):
                for extra in range(101):
                    held = observed(5*people+extra, people, k, "5_plus")
                    if held == (extra in allowed[people]):
                        mismatches.append((people, extra))
            self.assertEqual(len(mismatches), 0, (k, len(mismatches), mismatches[:4]))

    def test_nonintegral_above_average_and_positive_controls(self):
        for n, p, expected in ((31, 5, True), (37, 6, True), (44, 7, True), (46, 5, True),
                                (30, 5, False), (36, 6, False), (42, 7, False), (45, 5, False),
                                (56, 10, True), (55, 10, False), (72, 12, False)):
            with self.subTest(n=n, p=p):
                self.assertEqual(observed(n, p, 5, "5_plus"), expected)

    def test_restricted_projection_and_no_partial_output(self):
        for n, p in ((31, 5), (37, 6), (44, 7), (46, 5)):
            rows = band("5_plus", n, p)
            with self.subTest(n=n), tempfile.TemporaryDirectory() as work:
                args = sample(Path(work)/"sample", rows)
                with self.assertRaisesRegex(ValueError, "Disclosure review required"):
                    build.build(**args)
                self.assertFalse(args["output"].exists())
                pin = build.build(**args, review_only=True)
                decision = package.verify_tree(args["output"], pin=pin)["decision"]
                self.assertEqual(decision["state"], "held")
                tables = load(rows)
                key = key_for("test-coverage", tables["test-coverage"][0])
                answer = Lookup(tables).resolve("test-coverage", key, "record_count", **VERSION)
                self.assertEqual(answer["reason"], "disclosure_hold")
                self.assertNotIn("value", answer)

    def test_large_totals_preserve_integer_precision(self):
        huge = 10**14
        for n, p, k, warning in ((5*huge+1, huge, 5, True), (7*huge+1, huge, 5, False),
                                  (5*huge+9, huge, 9, False), (huge+1, 5, 5, True),
                                  (huge+1, 10, 5, True), (huge, 10, 5, False),
                                  (6*huge, huge, huge, False), (6*huge+1, huge, huge, True)):
            self.assertEqual(observed(n, p, k, "5_plus"), warning)


if __name__ == "__main__":
    unittest.main()
