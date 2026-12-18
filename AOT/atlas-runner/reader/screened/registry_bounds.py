"""Aggregate-only support checks on comparable released margins.

The scalar-specific checks need same-key whole-source margins and proved
identical missingness. Bounds never leave the validator. A clear result
here gives no authority to release anything.
"""


def forced_small_tail(surplus, contributors, k, *, minimum_positive=0):
    """Prove a small group using a validated capacity, never a headcount.

    Pad unused contributor slots with zero. With nonzero remainder there
    must be a contribution above the integer average. Each such contributor
    uses at least q+1 rows. If at least L slots must be positive, any
    k above-average contributors leave at least max(0,L-k) rows needed
    elsewhere. Otherwise this bound makes no finding.
    """
    if (any(type(n) is not int or n < 0 for n in (surplus, contributors, k, minimum_positive))
            or not k or (surplus and not contributors) or minimum_positive > min(surplus, contributors)):
        raise ValueError("Invalid repeat contributor capacity")
    if not surplus:
        return False
    q, remainder = divmod(surplus, contributors)
    reserve = max(0, minimum_positive - k)
    return remainder != 0 and (surplus - reserve) // (q + 1) < k


def support_bounds(*, people, records, repeated, valid, unknown, missing, conflicts, available):
    """Bounds on nonconflicting people with at least two available rows."""
    single = valid + unknown
    extra = records - people - repeated
    surplus = available - single - 2*conflicts
    # At most 'extra' surplus rows can be beyond second rows. Without
    # conflicts, a positive surplus must also involve at least one such person.
    lower = max(0, surplus - extra, int(conflicts == 0 and surplus > 0))
    upper = min(repeated - conflicts, single, surplus)
    return lower, upper


def assess_support(*, people, records, repeated, valid, unknown, missing, conflicts, available, k):
    """Check contradictions before any small support rule."""
    if any(type(n) is not int or n < 0 for n in
           (people, records, repeated, valid, unknown, missing, conflicts, available, k)) or not k:
        return "invalid"
    single = valid + unknown
    extra = records - people - repeated
    others = repeated - conflicts
    surplus = available - single - 2*conflicts
    if (people != single + missing + conflicts or not conflicts <= repeated <= people
            or extra < 0 or (extra and not repeated) or surplus < 0 or records-available < missing
            or (not single + conflicts and available)):
        return "invalid"
    lo, hi = support_bounds(people=people, records=records, repeated=repeated, valid=valid,
                            unknown=unknown, missing=missing, conflicts=conflicts, available=available)
    if lo > hi:
        return "invalid"
    # Each recognised or unknown person consumes one nonmissing row.
    # Each conflicting person consumes two and must repeat. Only people
    # who repeat AND have a value can contribute further available rows.
    # For missing rows only the entirely missing people have a minimum
    # of one. Anyone who repeats, including a mixed or conflicting
    # contributor, may contribute additional missing rows.
    # At least lo nonconflicting people have two available rows. At
    # most hi do, so all others among the nonconflicting repeaters
    # consume a missing surplus row. Never count either bound as exact.
    if (forced_small_tail(surplus, min(repeated, single + conflicts), k, minimum_positive=lo)
            or forced_small_tail(records - available - missing, repeated, k, minimum_positive=others - hi)):
        return "hold"
    # Surplus rows imply a non-empty group above class minimum, but are
    # not a headcount. The last two tests protect the repeater partition.
    # Likewise each missing row above the one-per-entirely-missing
    # minimum belongs to a nonempty group no larger than that excess.
    if (0 < others < k or 0 < surplus < k or 0 < records-available-missing < k
            or 0 < lo <= hi < k
            or 0 < others - hi <= others - lo < k
            or 0 < single - hi <= single - lo < k):
        return "hold"
    return "clear"
