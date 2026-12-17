"""Exhaustive fictional scalar assignments, independent of production bounds."""
from collections import defaultdict
from itertools import combinations_with_replacement
from typing import NamedTuple
import unittest

from test_registry_capacity import ACCEPT, HOLD, MISSING, decisions, registry, reviewed


NULL = frozenset({None})
SENTINEL = frozenset({None, 9})


class Margins(NamedTuple):
    people: int
    records: int
    repeated: int
    valid: int
    unknown: int
    missing: int
    conflicts: int
    available: int


class Witness(NamedTuple):
    nonconflicting_repeaters: int
    extra_rows: int
    extra_missing_rows: int
    twice: int
    fewer_than_two: int
    above_minimum: int
    above_missing_minimum: int


def person(rows, registry_missing=NULL, field_missing=NULL):
    tokens = [value for value in rows if value not in registry_missing]
    distinct = set(tokens)
    if not distinct:
        state = "missing"
    elif len(distinct) > 1:
        state = "conflict"
    else:
        state = "valid" if tokens[0] in (1, 2) else "unknown"
    return len(rows), sum(v not in field_missing for v in rows), state, len(tokens)


def summarize(group):
    sizes, available, states, _ = zip(*group)
    margins = Margins(len(group), sum(sizes), sum(size > 1 for size in sizes),
                      states.count("valid"), states.count("unknown"), states.count("missing"),
                      states.count("conflict"), sum(available))
    repeated = [count for size, _, state, count in group if size > 1 and state != "conflict"]
    # Count by person. A third distinct token still contributes one surplus row.
    extras = [max(0, count - (2 if state == "conflict" else 1)) for _, _, state, count in group]
    # Reserve one missing row only for an entirely missing person. A mixed
    # group contributes every one of its missing rows to the surplus.
    missing_extras = [size - count - int(state == "missing") for size, _, state, count in group]
    return margins, Witness(len(repeated), sum(extras), sum(missing_extras),
                            sum(n >= 2 for n in repeated), sum(n < 2 for n in repeated),
                            sum(n > 0 for n in extras), sum(n > 0 for n in missing_extras))


def oracle(max_people=5, max_rows=9, *, registry_missing=NULL, field_missing=NULL):
    """Group all distinct person multisets by the margins a caller can see."""
    alphabet = (None, 1, 2, 7) + ((9,) if 9 in registry_missing or 9 in field_missing else ())
    # Collapse equivalent per-person assignments before combining people.
    patterns = sorted({person(rows, registry_missing, field_missing)
                       for size in range(1, max_rows + 1)
                       for rows in combinations_with_replacement(alphabet, size)})
    cases = defaultdict(set)

    def visit(group, first, remaining):
        for index in range(first, len(patterns)):
            size = patterns[index][0]
            if size > remaining:
                break
            enlarged = group + (patterns[index],)
            margins, witness = summarize(enlarged)
            cases[margins].add(witness)
            if len(enlarged) < max_people and size < remaining:
                visit(enlarged, index, remaining - size)

    visit((), 0, max_rows)
    return dict(cases)


def all_margins(max_people=5, max_rows=9):
    """Include contradictions by varying record and repeater totals independently."""
    for people in range(1, max_people + 1):
        cuts = range(people + 1)
        for a, b, c in combinations_with_replacement(cuts, 3):
            for records in range(1, max_rows + 1):
                for repeated in cuts:
                    for available in range(records + 1):
                        yield Margins(people, records, repeated, a, b - a, c - b, people - c, available)


class ExhaustiveSupport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = oracle()

    def test_exact_support_extremes_have_witnesses(self):
        from screened.registry_bounds import support_bounds

        self.assertEqual(len(self.cases), 4638)
        for margins, assignments in self.cases.items():
            twice = {w.twice for w in assignments}
            actual = support_bounds(**margins._asdict())
            self.assertEqual(actual, (min(twice), max(twice)), margins)

    def test_disposition_for_every_assignment_and_contradiction(self):
        from screened.registry_bounds import assess_support

        for margins in all_margins():
            assignments = self.cases.get(margins)
            if assignments:
                repeaters, extras, missing_extras, twice, complement, _, _ = zip(*assignments)
                only_once = [margins.valid + margins.unknown - n for n in twice]
            for k in range(2, 6):
                expected = "invalid"
                if assignments:
                    # The same group must be small across all possible assignments.
                    forced = any(all(0 < count < k for count in group)
                                 for group in (repeaters, extras, missing_extras, twice, complement, only_once))
                    expected = "hold" if forced else "clear"
                self.assertEqual(assess_support(**margins._asdict(), k=k), expected, (margins, k))

    def test_unequal_surplus_can_belong_to_a_conflicted_person(self):
        from screened.registry_bounds import assess_support, support_bounds

        with_conflict = Margins(3, 9, 3, 2, 0, 0, 1, 6)
        assignments = self.cases[with_conflict]
        self.assertEqual({w.extra_rows for w in assignments}, {2})
        self.assertEqual({w.above_minimum for w in assignments}, {1, 2})
        self.assertEqual(support_bounds(**with_conflict._asdict()), (0, 2))
        self.assertEqual(assess_support(**with_conflict._asdict(), k=2), "clear")
        # Without a conflict someone in the single-token classes must have
        # repeated available values. This tiny margin tests the arithmetic only.
        no_conflict = Margins(3, 9, 3, 1, 1, 1, 0, 5)
        self.assertEqual(support_bounds(**no_conflict._asdict()), (1, 2))
        self.assertEqual(assess_support(**no_conflict._asdict(), k=3), "hold")

    def test_impossible_totals_take_priority_over_small_groups(self):
        from screened.registry_bounds import assess_support

        control = Margins(3, 4, 1, 1, 1, 1, 0, 2)
        self.assertEqual(assess_support(**control._asdict(), k=2), "hold")
        for mutation in (dict(people=2), dict(people=4), dict(repeated=4),
                         dict(valid=-1, unknown=3), dict(available=5)):
            self.assertEqual(assess_support(**control._replace(**mutation)._asdict(), k=2), "invalid")

    def test_missing_surplus_bounds_people_without_counting_them(self):
        from screened.registry_bounds import assess_support

        mixed = Margins(3, 9, 3, 3, 0, 0, 0, 7)
        assignments = self.cases[mixed]
        self.assertEqual({w.extra_missing_rows for w in assignments}, {2})
        self.assertEqual({w.above_missing_minimum for w in assignments}, {1, 2})
        self.assertEqual(assess_support(**mixed._asdict(), k=2), "clear")
        for available, expected in ((6, "clear"), (7, "hold"), (8, "hold"), (9, "clear")):
            with self.subTest(available=available):
                margins = mixed._replace(available=available)
                self.assertEqual(assess_support(**margins._asdict(), k=3), expected)

    def test_extra_missing_sentinel_only_preserves_equal_predicates(self):
        from screened.registry_bounds import assess_support

        self.assertEqual(oracle(registry_missing=SENTINEL, field_missing=SENTINEL), self.cases)
        # Even two equally released margins can hide a different row predicate.
        unequal = oracle(max_people=2, max_rows=4, registry_missing=SENTINEL)
        margins = Margins(2, 4, 2, 1, 1, 0, 0, 3)
        self.assertEqual({w.twice for w in self.cases[margins]}, {1})
        self.assertEqual({w.twice for w in unequal[margins]}, {0, 1})
        impossible = Margins(1, 1, 0, 0, 0, 1, 0, 1)
        self.assertIn(impossible, unequal)
        self.assertEqual(assess_support(**impossible._asdict(), k=2), "invalid")


class RegistryOracle(unittest.TestCase):
    def test_single_value_complement_with_more_repeaters_than_recorded_people(self):
        for available, expected in ((115, ACCEPT), (116, HOLD), (118, HOLD), (119, HOLD), (120, ACCEPT)):
            rows = registry(available, "integer", records=170, repeats=70)
            rows["relationship-coverage"][0]["cardinality"] = "many_to_many"
            self.assertEqual(decisions(rows, reviewed(rows)), expected)
            self.assertEqual(decisions(rows, None), ACCEPT)

    def test_missing_row_surplus_requires_matching_predicates(self):
        for available, pinned in ((80, ACCEPT), (84, HOLD), (85, ACCEPT)):
            with self.subTest(available=available):
                rows = registry(available, "integer", records=125, repeats=10)
                self.assertEqual(decisions(rows, None), ACCEPT)
                self.assertEqual(decisions(rows, reviewed(rows)), pinned)

    def test_correct_incomparable_sentinel_interpretation(self):
        # A fictional registry removes 9. The source counts every non-NULL.
        # The same released margins have different implications under a
        # separately pinned NULL-only interpretation.
        for sentinel_rows, pinned in ((1, HOLD), (11, MISSING)):
            with self.subTest(sentinel_rows=sentinel_rows):
                extra = [9] * sentinel_rows + [None] * (40 - sentinel_rows)
                groups = ([(1, value) for value in extra[:10]] + [(1,)] * 5 + [(2,)] * 45
                          + [(7,)] * 10 + [(value,) for value in extra[10:]])
                margins, witness = summarize([person(g, SENTINEL, NULL) for g in groups])
                self.assertEqual(margins, Margins(100, 110, 10, 60, 10, 30, 0, 70 + sentinel_rows))
                self.assertEqual(witness.extra_rows, 0)
                rows = registry(margins.available, "integer", records=110, repeats=10, unknown=10)
                self.assertEqual(decisions(rows, None), ACCEPT)
                self.assertEqual(decisions(rows, reviewed(rows)), pinned)


if __name__ == "__main__":
    unittest.main()
