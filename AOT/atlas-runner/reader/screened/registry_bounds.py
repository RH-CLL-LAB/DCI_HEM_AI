"""Aggregate-only checks for a scalar with proved identical missingness.

Call only for released, same-key whole-source margins. Bounds never leave
the validator. A clear result here gives no authority to release anything.
"""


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
