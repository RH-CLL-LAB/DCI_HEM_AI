"""Bounds on disjoint record sets sharing an exact eligible population.

Only aggregate inequalities are evaluated. Never produce an allocation,
report a residual, expand counts to people or infer a hidden clinical value.
Runtime and storage are linear in the number of published groups.
"""
from __future__ import annotations

from collections import Counter
import re


def _integer_bins(categories):
    """The reviewed crosswalk asserts identity of canonical integer tokens.

    The repeated-form producer groups only unsigned strings up to six
    digits. Negative and longer integers enter its unrecognised bin.
    """
    counts = Counter()
    for cell in categories:
        token = cell["code"]
        if type(token) is not str or not re.fullmatch(r"0|-?[1-9][0-9]*", token):
            return None
        if token.startswith("-") or len(token) > 6:
            label = "unrecognised"
        elif token in ("0", "1"):
            label = "one" if token == "1" else "zero"
        else:
            label = "two_to_four" if int(token) <= 4 else "five_plus"
        counts[label] += cell["n"]
    return counts


def assess_registry_partition(owner, bins, *, entirely_missing, k, registry_floor, categories=None):
    """Check a complete v1 partition and a coextensive reviewed registry.

    The caller proves identical key, population and NULL predicate. People
    may occupy several recorded bins. Their sum only bounds the union.
    Only the missing group has a known exclusive margin in general.
    """
    records, people, repeaters = owner
    available = {name: part for name, part in bins.items() if name != "missing"}
    absent_records, any_missing, _ = bins.get("missing", (0, 0, 0))
    recorded = people - entirely_missing
    mixed = any_missing - entirely_missing
    memberships = [p for _, p, _ in available.values()]
    if not (0 <= mixed <= min(recorded, repeaters) and
            max(memberships, default=0) <= recorded <= sum(memberships)):
        return "invalid"
    # The v1 producer screens exclusive, shared and outside-surplus
    # margins before permitting a complete partition. A mandatory failure
    # here contradicts the asserted producer even for a private build.
    surplus = records - absent_records - recorded
    if (surplus < 0 or bool(recorded) != (records > absent_records) or
            any(0 < n < k for n in (mixed, entirely_missing, recorded, surplus))):
        return "invalid"
    # Under the independent crosswalk each recognised person occupies
    # exactly one bin even if they repeat there. Unknown and conflicting
    # people can add membership in a bin. Never add those across bins.
    margins = [mixed, recorded - mixed, repeaters - mixed, surplus]
    if categories is not None:
        known = _integer_bins(categories)
        if known is None or not known.keys() <= available.keys():
            return "invalid"
        unresolved = recorded - sum(known.values())
        for name, (_, people_in_bin, _) in available.items():
            additional = people_in_bin - known[name]
            if not 0 <= additional <= unresolved:
                return "invalid"
            margins.extend((additional, unresolved - additional))
    if any(0 < n < registry_floor for n in margins):
        return "hold"
    return "clear"


def _feasible(owner, groups, remaining):
    """Cover repeaters by a repetition in a group or two different groups.

    A group's local singles must accommodate the owner's nonrepeaters.
    One repeated membership can cover one owner repeater. Maximising this
    cover leaves the fewest people needing two different singleton slots.
    Each extra covered person removes at most one slot and one slot of
    per-group capacity for the uncovered people. An unclassified record
    is at most one free slot and has no within-group constraint.
    """
    records, people, repeat = owner
    if not (0 <= repeat <= people <= records and records >= people + repeat
            and (repeat or records == people) and (people or not records) and remaining >= 0):
        return False
    singles = people - repeat
    size = remaining
    minimum = maximum = forced_singles = 0
    capacity = []
    for n, p, r in groups:
        if not (0 <= p <= min(n, people) and (p or not n)):
            return False
        lo, hi = int(n > p), min(n - p, p, repeat)
        if lo > hi or r is not None and not lo <= r <= hi:
            return False
        if r is not None:
            lo = hi = r
        size += p
        minimum += lo
        maximum += hi
        forced_singles += max(0, p - repeat)
        capacity.append(p - hi)
    if size < people or forced_singles > singles or size - minimum < singles:
        return False
    need = repeat - maximum
    if need <= 0:
        return True
    # Match two distinct groups per remaining repeater. Any one group
    # contributes at most one membership per person. Reserve singles too.
    return (size - maximum >= singles + 2 * need and
            remaining + sum(min(c, need) for c in capacity) >= 2 * need)


def _pair_risk(parts, shared, repeat, k):
    """Bound the four repeat patterns without assigning a person to a cell.

    Within the shared group, the two local repeat margins add up to
    shared + delta. Their intersection exceeds the neither margin by
    delta. Intersect the feasible intervals before testing small support.
    """
    if any(r is None for _, _, r in parts):
        return False
    delta = sum(r for _, _, r in parts) - repeat
    total = shared + delta
    floor = max(0, delta)
    limits = [(max(floor, shared - p + r), min(shared, r)) for _, p, r in parts]
    a, b = limits
    low, high = max(a[0], total - b[1]), min(a[1], total - b[0])
    cap = min(high, total - low, total // 2)

    def exposed(left, right):
        return 0 < left <= right < k

    if exposed(floor, cap) or exposed(floor - delta, cap - delta):
        return True
    for (_, p, r), (lo, hi) in zip(parts, ((low, high), (total - high, total - low))):
        if (exposed(lo, hi) or exposed(shared - hi, shared - lo) or
                exposed(max(0, 2 * lo - total), hi - floor) or
                exposed(r - hi, r - lo) or
                exposed(p - shared - r + lo, p - shared - r + hi) or
                exposed(r - cap, r - floor)):
            return True
    return False


def assess(owner, parts, k):
    """Classify margins without authorising use. Missing repeats are unknown.

    The caller establishes the disjoint-record contract. Any residual is a
    capacity bound only. No assumptions about the number of unreleased
    groups, or which people they contain, can justify a positive decision.
    """
    parts = tuple(parts)
    n, people, repeat = owner
    remaining = n - sum(a for a, _, _ in parts)
    if not _feasible(owner, parts, remaining):
        return "invalid"
    if not parts:
        return "uncertain" if n else "clear"

    def small(x):
        return 0 < x < k

    # No record beyond a second visit means every additional record
    # inside a group belongs to a different local repeater. Local singles
    # may still be global singles, so these are not crossing counts.
    if n == people + repeat:
        parts = tuple((a, p, a - p) for a, p, _ in parts)
    if small(repeat) or any(
            small(p) or small(people - p) or
            (r is not None and (small(r) or small(p - r) or small(repeat - r)))
            for _, p, r in parts):
        return "hold"
    members = sum(p for _, p, _ in parts)
    if remaining:
        # Only a disjoint witness with ample room for the uncovered people
        # and repeaters can exclude a forced small displayed intersection.
        if members + k <= people and all(r is not None for _, _, r in parts):
            available = repeat - sum(r for _, _, r in parts)
            uncovered = people - members
            # If everyone repeats, each local singleton can have one
            # further visit in the residual, without joining two displayed
            # groups. All displayed singleton margins were checked above.
            spare = remaining - uncovered - available
            if repeat == people and spare >= 0 and not small(spare):
                return "clear"
            if (0 <= available <= uncovered and not small(available)
                    and not small(uncovered - available)
                    and remaining >= uncovered + available
                    and (available or remaining == uncovered)):
                return "clear"
        return "uncertain"

    extra = members - people
    if extra == 0:
        # Owner singles and repeaters partition exactly when nobody spans
        # groups. Tighten each local interval with all the other margins.
        ranges = [(int(a > p), min(a - p, p, repeat)) if r is None else (r, r)
                  for a, p, r in parts]
        lower = sum(lo for lo, _ in ranges)
        upper = sum(hi for _, hi in ranges)
        for (a, p, _), (lo, hi) in zip(parts, ranges):
            left = max(lo, repeat - upper + hi)
            right = min(hi, repeat - lower + lo)
            outside = people - repeat - p
            if any(0 < low <= high < k for low, high in (
                    (left, right), (p - right, p - left), (a - p - right, a - p - left),
                    (repeat - right, repeat - left), (outside + left, outside + right))):
                return "hold"
        return "clear"
    if len(parts) == 2:
        # Unknown within-group repeat margins can force a small exclusive
        # singleton class even when both displayed groups are large.
        if any(r is None for _, _, r in parts):
            return "uncertain"
        if _pair_risk(parts, extra, repeat, k):
            return "hold"
        # Each additional membership in a two-part partition is shared.
        return "hold" if any(small(x) for x in
                             (extra, repeat - extra, *(p - extra for _, p, _ in parts))) else "clear"

    width = len(parts) - 1
    lower = max((extra + width - 1) // width, extra - (n - people - repeat))
    upper = min(extra, repeat)
    if 0 < upper < k or (0 < repeat - lower < k and upper < repeat):
        return "hold"
    if lower < k or (lower < repeat and upper > repeat - k):
        return "uncertain"
    if n == 2 * people and people == repeat:
        # Every person contributes exactly two records. Test inequalities
        # on incident memberships, never construct a table of pair counts.
        active = 0
        for records, size, _ in parts:
            degree = 2 * size - records
            active += degree > 0
            if (small(records - size) or small(degree) or
                    extra - k < degree < extra):
                return "hold"
        # At most three active groups uniquely determine the edges.
        return "clear" if active <= 3 else "uncertain"

    # With all singleton slots needed by nonrepeaters, the remaining
    # memberships are all local repeats. If every group has enough of
    # these to accommodate all extra memberships with safe complements,
    # every pair can be the sole overlapping pair. No specific pair or
    # higher intersection is forced. Both extremal witnesses are safe.
    if (all(r is not None and r >= extra and not small(p - extra) for _, p, r in parts)
            and sum(p - r for _, p, r in parts) == people - repeat):
        return "clear"
    return "uncertain"
