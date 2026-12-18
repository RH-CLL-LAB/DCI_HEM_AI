"""Fictional registry disclosure challenges. An accepted build still abstains."""
import unittest

from test_registry_capacity import (
    ACCEPT, HOLD, MISSING, REGISTRY, REPEATS, ROWS, decisions, registry, reviewed, validation, withheld,
)


def _pinned(name, expected, available, *, conflicts=0, records=110):
    rows = registry(available, "integer", records=records, repeats=10, conflicts=conflicts)
    return name, rows, expected, reviewed(rows)


def _controls():
    # Intentional repeats of four integer controls in test_registry_capacity.
    for label, available, conflicts, expected in (
        ("zero", 0, 0, ROWS), ("short", 55, 0, ROWS),
        ("no repeats", 80, 10, REPEATS), ("exact", 60, 0, ACCEPT),
    ):
        rows = registry(available, "integer", conflicts=conflicts)
        yield "disclosure replay integer " + label, rows, expected, None


def _repeaters():
    # At most ten people can conflict. The published conflict count alone
    # partitions the repeaters, even when availability is withheld.
    for count, expected in ((5, ACCEPT), (6, HOLD), (9, HOLD), (10, ACCEPT), (15, REPEATS)):
        yield _pinned(f"disclosure conflicts {count}", expected, 60 + 2*count, conflicts=count)
    for kind in ("integer", "text"):
        for hidden in (False, True):
            rows = registry(78, kind, records=110, repeats=10, conflicts=9)
            label = "hidden" if hidden else "visible"
            yield f"disclosure unpinned {kind} {label}", withheld(rows) if hidden else rows, HOLD, None


def _two_rows():
    # Both sides of the two-row partition matter, as do the impossible
    # margins on either side of the feasible range.
    for available, expected in (
        (59, ROWS), (60, ACCEPT), (61, HOLD), (64, HOLD), (65, ACCEPT),
        (66, HOLD), (69, HOLD), (70, ACCEPT), (71, MISSING),
    ):
        yield _pinned(f"disclosure two rows {available}", expected, available)


def _unequal():
    # A surplus record can belong to a person already counted. These cases
    # test whether a small group is forced, without claiming its exact size.
    for count, minimum in ((0, 60), (5, 70)):
        for extra, expected in ((0, ACCEPT), (1, HOLD), (4, HOLD), (5, ACCEPT)):
            yield _pinned(f"disclosure unequal {count} plus {extra}", expected, minimum + extra,
                          records=125, conflicts=count)


def cases():
    yield from _controls()
    yield from _repeaters()
    yield from _two_rows()
    yield from _unequal()


def expect():
    return {name: (ordinary[0], private[0]) for name, _, (ordinary, private), _ in cases()}


def paired():
    results = []
    for name, rows, expected, policy in cases():
        actual = decisions(rows, policy)
        if actual != expected:
            raise AssertionError("Wrong registry decision or reason for " + name)
        results.append(dict(id=name, ordinary=actual[0][0], private=actual[1][0]))
    return results


def tail_cases():
    """New builder decisions, separate from the thirty earlier controls."""
    for extra, expected in ((5, ACCEPT), (6, HOLD), (9, HOLD), (10, ACCEPT)):
        rows = registry(60, "integer", records=105 + extra, repeats=5)
        yield f"source surplus {extra}", withheld(withheld(rows), summary=True), expected, None
    for n, expected in ((50, ACCEPT), (51, HOLD)):
        # All twenty source repeaters can have five rows each. The
        # descriptor alone has five repeaters among forty people.
        rows = registry()
        rows["test-coverage"] = []
        rows["source-populations"][0]["repeated"] = 20
        rows["aggregate-products"][0].update(record_count=n, repeated=5, share_of_eligible=str(n/160))
        yield f"descriptor repeat support {n}", rows, expected, None
    for direction in ("available", "missing"):
        for extra, expected in ((4, HOLD), (5, ACCEPT), (6, HOLD), (9, HOLD), (10, ACCEPT)):
            count = 60 + (extra if direction == "available" else 20 - extra)
            rows = registry(count, "integer", records=120, repeats=5)
            yield f"{direction} tail {extra}", rows, expected, reviewed(rows)
        # Six to eight repeaters isolate one forced side. Nine is the
        # first case whose above-average group could contain five people.
        for r in range(6, 10):
            count = 60 + (r+1 if direction == "available" else 3*r-1)
            rows = registry(count, "integer", records=100+4*r, repeats=r)
            yield f"{direction} threshold {r}", rows, HOLD if r < 9 else ACCEPT, reviewed(rows)
        rows = registry(66 if direction == "available" else 74, "integer", records=120, repeats=5)
        reviewed(rows)
        yield f"{direction} tail unpinned", rows, ACCEPT, None
    for n, expected in ((10, ACCEPT), (11, HOLD), (15, ACCEPT)):
        # Ten repeaters, but at most five can contribute recorded extras.
        rows = registry(n, "integer", records=140, repeats=10)
        rows[REGISTRY][0].update(n_valid=5, n_missing=95, category_counts_json='[{"code":"1","n":5}]')
        yield f"recorded contributor limit {n}", rows, expected, reviewed(rows)


def tail_paired():
    results = []
    for name, rows, expected, policy in tail_cases():
        actual = decisions(rows, policy)
        if actual != expected:
            raise AssertionError("Wrong repeat support or reason for " + name)
        results.append(dict(id=name, ordinary=actual[0][0], private=actual[1][0]))
    return results


def _parts(rows):
    """Reproduce the CSV representation for isolated support checks."""
    def row(table, index):
        source = rows[table][index]
        return {key: str(source.get(key, "")) for key in validation.SCHEMAS[table].split()}
    return row(REGISTRY, 0), row("field-evidence", -1), row("source-populations", 1)


class RegistryDisclosure(unittest.TestCase):
    def check_cases(self, examples):
        for name, rows, expected, policy in examples:
            with self.subTest(case=name):
                self.assertEqual(decisions(rows, policy), expected)

    def test_capacity_replays(self):
        self.assertEqual(len(expect()), 30)
        self.check_cases(_controls())

    def test_repeater_complement_without_availability(self):
        self.check_cases(_repeaters())

    def test_exact_two_row_support(self):
        self.check_cases(_two_rows())

    def test_unequal_surplus_bounds(self):
        self.check_cases(_unequal())

    def test_tail_risk_and_comparable_controls(self):
        self.assertEqual(len({case[0] for case in tail_cases()}), 29)
        self.check_cases(tail_cases())

    def test_stricter_summary_minimum(self):
        # Six conflicting people is itself releasable at this field's floor.
        # Eleven repeaters leave five others. Twelve leave a full six.
        for repeated, expected in ((11, HOLD), (12, ACCEPT)):
            with self.subTest(repeated=repeated):
                rows = registry(72, "integer", records=100 + repeated, repeats=repeated, conflicts=6)
                rows[REGISTRY][0]["minimum_cell_count"] = 6
                self.assertEqual(decisions(withheld(rows), None), expected)
        # The same field floor applies to a partition proved by the NULL policy.
        rows = registry(65, "integer", records=110, repeats=10)
        rows[REGISTRY][0]["minimum_cell_count"] = 6
        self.assertEqual(decisions(rows, reviewed(rows)), HOLD)

    def test_predicates_require_independent_proof(self):
        rows = registry(61, "integer", records=110, repeats=10)
        reviewed(rows)  # The matching profile and checksum alone prove no equality.
        self.assertEqual(decisions(rows, None), ACCEPT)
        self.assertEqual(decisions(registry(61, "text", records=110, repeats=10), None), ACCEPT)

    def test_boolean_label_and_null_pin_do_not_prove_a_two_token_domain(self):
        rows = registry(70, "boolean", unknown=10)
        policy = reviewed(rows)
        policy["fields"][0]["column_type"] = "boolean"
        self.assertEqual(decisions(rows, policy), ACCEPT)

    def test_impossible_capacity_still_rejects_when_complement_is_small(self):
        rows = registry(77, "integer", records=110, repeats=10, conflicts=9)
        self.assertEqual(decisions(rows, reviewed(rows)), ROWS)


class RegistryResultTests(unittest.TestCase):
    def check_result(self, parts, status, risk, policy=None):
        result = validation._registry_result(*parts, policy, 5)
        self.assertIs(result.risk, risk)
        self.assertEqual(result.status, status)
        self.assertEqual(validation.registry_support(*parts, policy), status)

    def test_withheld_availability_and_summary_have_different_support(self):
        for kind in ("integer", "text", "numeric"):
            with self.subTest(kind=kind):
                rows = registry(78, kind, records=110, repeats=10, conflicts=9)
                self.check_result(_parts(rows), "unresolved", True)
                self.check_result(_parts(withheld(rows)), "not_released", True)
                self.check_result(_parts(withheld(rows, summary=True)), "not_released", False)

    def test_incomparable_scopes_cannot_establish_a_complement(self):
        parts = _parts(registry(78, "integer", records=110, repeats=10, conflicts=9))
        for position, change in (
            (0, dict(source_column="flag")), (0, dict(table_name="Oak")),
            (1, dict(alias_of="Oak")), (1, dict(column_type="integer[]")),
            (1, dict(record_scope="linked_only")), (1, dict(run_id="other")),
            (2, dict(table_name="Oak")), (2, dict(build_id="other")),
            (2, dict(denominator="linked_only")), (2, dict(route="indirect")),
            (2, dict(eligible="100", excluded="10")),
        ):
            with self.subTest(position=position, change=change):
                altered = list(parts)
                altered[position] = dict(parts[position], **change)
                self.check_result(altered, "unresolved", False)

    def test_exact_key_needed_for_two_row_partition(self):
        rows = registry(61, "integer", records=110, repeats=10)
        reviewed(rows)
        parts = _parts(rows)
        self.check_result(parts, "unresolved", False)
        self.check_result(parts, "unresolved", False, frozenset({("Oak", "Flag"), ("oak", "flag")}))
        self.check_result(parts, "validated", True, frozenset({("oak", "Flag")}))


if __name__ == "__main__":
    unittest.main()
