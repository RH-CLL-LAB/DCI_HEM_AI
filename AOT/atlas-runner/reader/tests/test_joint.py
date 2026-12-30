"""Independent finite allocation oracle and synthetic package decision tests.

Each fictional person has a bag of visits. Choosing group labels with
replacement allows repeat visits and people in several groups.
No production bounds or partition routines contribute to the oracle.
"""
from collections import Counter
from itertools import combinations, combinations_with_replacement, permutations
from pathlib import Path
import tempfile
import unittest

from test_build import build, package, sample
from test_validate import _fixtures
from screened.validate import _joint_assessment


def _allocations(total, width, minimum=1):
    """Enumerate unlabeled people. Keep group labels and repeated visits."""
    if not total:
        yield ()
        return
    for visits in range(minimum, total + 1):
        for suffix in _allocations(total - visits, width, visits):
            for bundle in combinations_with_replacement(range(width), visits):
                if not suffix or len(suffix[0]) > visits or bundle <= suffix[0]:
                    yield (bundle,) + suffix


def _small_cells(bundles, width, partial, k):
    """Return labels of small groups directly observed in this fictional world."""
    active = range(width - int(partial))
    groups = [{i for i, bag in enumerate(bundles) if g in bag} for g in active]
    cells = {}
    for g, h in combinations(active, 2):
        cells["both", g, h] = len(groups[g] & groups[h])
        cells["only", g, h] = len(groups[g] - groups[h])
        cells["only", h, g] = len(groups[h] - groups[g])
    masks = Counter(tuple(g for g in active if g in bag) for bag in bundles)
    cells.update(masks)
    if not partial:
        cells["across"] = sum(len(set(bag)) > 1 for bag in bundles)
        cells["within"] = sum(len(bag) > 1 and len(set(bag)) == 1 for bag in bundles)
    return {name for name, count in cells.items() if 0 < count < k}


def _repeat_risks(bundles, k):
    states = Counter(tuple(min(2, bag.count(g)) for g in range(2)) for bag in bundles)
    return {("repeats", a, b) for (a, b), size in states.items() if 0 < size < k}


def _worlds(total, width, k):
    """Map all attainable margins to the cells unsafe in every realisation."""
    worlds = {}
    for bundles in _allocations(total, width):
        parts = tuple((sum(b.count(g) for b in bundles),
                       sum(g in b for b in bundles),
                       sum(b.count(g) >= 2 for b in bundles)) for g in range(width))
        if not all(n for n, _, _ in parts):
            continue
        owner = total, len(bundles), sum(len(b) > 1 for b in bundles)
        for partial in ([False, True] if width > 2 else [False]):
            shown = parts[:-1] if partial else parts
            cells = _small_cells(bundles, width, partial, k)
            for view in (shown, tuple((n, p, None) for n, p, _ in shown)):
                risks = cells
                if width == 2:
                    risks = cells | _repeat_risks(bundles, k)
                key = owner, view
                if key in worlds:
                    worlds[key].intersection_update(risks)
                else:
                    worlds[key] = risks.copy()
    return worlds

def _calendar(overlap):
    # Construct visits from people rather than deriving individual pairs from
    # aggregate margins. Everyone has exactly two visits in these examples.
    bags = [(0, 0)] * 10 + [(1, 1)] * 10 + [(2, 2)] * (10 - overlap)
    bags += [(0, 1)] * overlap + [(0, 2)] * 5 + [(1, 2)] * 5
    return tuple((sum(b.count(g) for b in bags), sum(g in b for b in bags), None)
                 for g in range(3))


def _calendar_rows(parts):
    rows = _fixtures()
    year = rows["test-coverage"][0]
    rows["test-coverage"] = [
        dict(year, metric="year", group_value=str(2045 + i), record_count=n, person_count=p)
        for i, (n, p, _) in enumerate(parts)
    ]
    return rows


def _markers(repeats, parts, *, separate=False):
    """Two marker summaries in one result field, or in independent fields."""
    rows = _fixtures()
    rows["test-coverage"].clear()
    rows["source-populations"][0]["repeated"] = repeats
    ref = rows["npu_display_dictionary"]
    ref.append(dict(ref[0], code="X099", label="Oak leaves"))
    rows["npu_dictionary_summary"][0]["value"] = len(ref)
    products = rows["aggregate-products"]
    other = dict(products[0], descriptor="X099")
    products.append(other)
    if separate:
        jobs, operations = rows["collection-outcomes"], rows["measurement-operations"]
        jobs.append(dict(jobs[0], field="When", id="opaque-C"))
        operations.append(dict(operations[0], value_column="When"))
        other["id"] = jobs[-1]["id"]
    for row, (n, p, r) in zip((products[0], other), parts, strict=True):
        row.update(record_count=n, person_count=p, repeated=r, share_of_eligible=str(n / 160))
    return rows


class AllocationOracleTests(unittest.TestCase):
    def test_tiny_complete_and_partial_populations(self):
        # The reduced threshold belongs exclusively to this mathematical test.
        # All full package checks below use the original minimum of five.
        k = 2
        checks = Counter()
        for width in (2, 3, 4):
            worlds = _worlds(6, width, k)
            for (owner, parts), risks in worlds.items():
                with self.subTest(owner=owner, parts=parts):
                    status = _joint_assessment(owner, parts, k)
                    self.assertIn(status, {"clear", "hold", "uncertain"})
                    if risks:
                        self.assertNotEqual(status, "clear")
                    checks[status] += 1
                    checks["partial"] += sum(n for n, _, _ in parts) < owner[0]
                    checks["unsafe"] += bool(risks)
        self.assertEqual(sum(checks[key] for key in ("clear", "hold", "uncertain")), 2294)
        self.assertGreaterEqual(checks["unsafe"], 1764)
        self.assertGreater(checks["partial"], 0)
        self.assertGreater(checks["clear"], 0)
        self.assertGreater(checks["hold"], 0)

    def test_unattainable_repeat_totals(self):
        # Alter just the total repeat count. Membership of the enumerated set
        # decides whether any allocation could still realise the margins.
        impossible = set()
        for width in (2, 3, 4):
            worlds = _worlds(6, width, 2)
            for (n, p, _), parts in worlds:
                for r in range(1, min(n - p, p) + 1):
                    candidate = (n, p, r), parts
                    if candidate not in worlds:
                        impossible.add(candidate)
        self.assertEqual(len(impossible), 407)
        for owner, parts in impossible:
            with self.subTest(owner=owner, parts=parts):
                self.assertIn(_joint_assessment(owner, parts, 2), {"invalid", "uncertain"})

    def test_permutation_invariance(self):
        for owner, parts, expected in (
                ((80, 40, 40), _calendar(1), "hold"),
                ((80, 40, 40), _calendar(5), "clear"),
                ((80, 40, 40), ((25, 20, None), (25, 15, None), (30, 18, None)), "invalid"),
                ((160, 80, 60), ((75, 30, 25), (80, 40, 35)), "invalid"),
                ((160, 80, 80), ((60, 30, 30), (80, 40, 40)), "clear")):
            for order in set(permutations(parts)):
                with self.subTest(parts=order):
                    self.assertEqual(_joint_assessment(owner, order, 5), expected)


class JointPackageTests(unittest.TestCase):
    def assert_decision(self, rows, expected):
        for review in (False, True):
            with self.subTest(review=review), tempfile.TemporaryDirectory() as work:
                args = sample(Path(work) / "fixture", rows)
                site = args["output"]
                if expected == "invalid":
                    with self.assertRaises(ValueError) as error:
                        build.build(**args, review_only=review)
                    self.assertNotIn("Disclosure review required", str(error.exception))
                    self.assertFalse(site.exists())
                elif expected == "hold" and not review:
                    with self.assertRaisesRegex(ValueError, "^Disclosure review required before release$"):
                        build.build(**args)
                    self.assertFalse(site.exists())
                else:
                    pin = build.build(**args, review_only=review)
                    manifest = package.verify_tree(site, pin=pin)
                    self.assertTrue(manifest["review_only"])
                    for module in (Path(build.__file__).parent).glob("*.py"):
                        self.assertEqual(manifest["source_sha256"][module.name], package.digest(module))
                    self.assertEqual(manifest["disclosure_hold"], expected == "hold")
                    state = "held" if expected == "hold" else "review_only" if review else "unresolved"
                    self.assertEqual(manifest["release_state"], state)
                    self.assertFalse((site / "downloads").exists())

    def test_complete_years(self):
        for overlap in (0, 1, 4, 5):
            with self.subTest(overlap=overlap):
                self.assert_decision(_calendar_rows(_calendar(overlap)),
                                     "hold" if 0 < overlap < 5 else "clear")

    def test_impossible_years(self):
        # The first group would need more single visits than both others
        # together can accommodate, although all displayed counts are large.
        self.assert_decision(_calendar_rows(((25, 20, None), (25, 15, None), (30, 18, None))), "invalid")

    def test_two_markers(self):
        # Shared members may repeat in the first group and visit the second
        # only once. The total number of repeaters therefore stays fixed.
        for overlap in (0, 1, 4, 5):
            parts = (75, 35, 30), (85, 45 + overlap, 30)
            with self.subTest(overlap=overlap):
                self.assert_decision(_markers(60, parts), "hold" if 0 < overlap < 5 else "clear")

    def test_distinct_people_and_residual_capacity(self):
        for second in (80, 85):
            with self.subTest(second=second):
                self.assert_decision(_markers(60, ((75, 30, 25), (second, 40, 35))), "invalid")
        self.assert_decision(_markers(80, ((60, 30, 30), (80, 40, 40))), "clear")

    def test_joint_repeat_and_single_support(self):
        for owner, groups in (
                ((45, 20, 20), ((21, 10, None), (24, 10, None))),
                ((20, 10, 5), ((10, 5, None), (10, 5, None))),
                ((31, 16, 10), ((10, 10, None), (21, 11, None))),
                ((160, 80, 60), ((73, 35, 30), (75, 35, 30)))):
            for pair in permutations(groups):
                self.assertIn(_joint_assessment(owner, pair, 5), {"hold", "uncertain"})
        self.assert_decision(_markers(60, ((73, 35, 30), (75, 35, 30))), "hold")
        # A local singleton need not appear in another *displayed* group.
        self.assertEqual(_joint_assessment((80, 40, 40), ((5, 5, 0), (20, 10, 10)), 5),
                         "clear")
        single = _calendar_rows(())
        single["source-populations"][0]["repeated"] = 60
        single["aggregate-products"][0].update(record_count=148, person_count=70,
                                               repeated=60, share_of_eligible="0.925")
        self.assert_decision(single, "hold")
        self.assertEqual(_joint_assessment((40, 20, 10), ((10, 10, None), (30, 10, None)), 5),
                         "clear")
        for parts in (((80, 40, 40), (80, 45, 21)), ((70, 35, 30), (90, 50, 34))):
            for order in permutations(parts):
                self.assert_decision(_markers(60, order), "hold")
        self.assert_decision(_markers(60, ((80, 40, 40), (80, 45, 25))), "clear")
        for parts in (((39, 20, None), (41, 25, None)),
                      ((39, 20, None), (25, 15, None), (16, 10, None))):
            rows = _calendar_rows(parts)
            rows["source-populations"][0]["repeated"] = 60
            rows["aggregate-products"][0].update(person_count=45, repeated=35)
            self.assert_decision(rows, "hold")
            if len(parts) == 2:
                for row in rows["test-coverage"]:
                    row.update(metric="scope", group_value="observed_category")
                rows["test-coverage"][1].update(observed_unit="fictional",
                                                unit_status="observed_unverified")
                self.assert_decision(rows, "hold")

    def test_disjoint_people_require_enough_repeaters(self):
        parts = (70, 35, 35), (90, 45, 45)
        self.assert_decision(_markers(60, parts), "invalid")
        self.assert_decision(_markers(80, parts), "clear")

    def test_independent_channels_are_never_combined(self):
        parts = (75, 30, 25), (85, 40, 35)
        self.assert_decision(_markers(60, parts, separate=True), "clear")


if __name__ == "__main__":
    unittest.main()
