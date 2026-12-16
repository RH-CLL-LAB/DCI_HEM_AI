"""Fictional boundary tests. Never infer people from record complements."""
import tempfile
import unittest
from pathlib import Path

from test_build import build, package, sample
from test_consistency import candidate, recording
from test_contract import load
from test_coverage_integrity import availability, YEARS
from test_failed_coverage import empty
from test_interop import coverage


def half_missing(available):
    rows = recording(available)
    records = rows['aggregate-products']
    owner = records[0]
    # No frequency detail is available with unequal nested result counts.
    rows['test-coverage'].clear()
    records[:] = [r for r in records if r['id'] != owner['id'] or r is owner]
    for label in ('recorded', 'missing'):
        records.append(dict(owner, group_value=label, record_count=40, person_count=20,
                            repeated=20, share_of_eligible='0.25'))
    return rows


def entire_scope(available):
    rows = recording(available)
    rows['test-coverage'].clear()
    for product in rows['aggregate-products']:
        if product['id'] == rows['collection-outcomes'][0]['id']:
            product.update(share_of_eligible=1, record_count=160, person_count=80, repeated=80)
    return rows


def diagnostic(available, module):
    rows = recording(available)
    owner = rows['aggregate-products'][0]
    rows['aggregate-products'] = [r for r in rows['aggregate-products'] if r['id'] != owner['id'] or r is owner]
    rows['collection-outcomes'].append(dict(rows['collection-outcomes'][0], module=module, id='diagnostic',
                                            screen='screened', review='diagnostic_only', basis='descriptive_shape_only'))
    rows['aggregate-products'].append(dict(owner, id='diagnostic', descriptor='all', record_count=160,
                                          person_count=80, repeated=80, share_of_eligible=1, group_value='parsed',
                                          local_group='not_applicable', terminology='not_applicable'))
    return rows


def candidate_classes(available, label):
    rows = candidate(available)
    rows['field-evidence'][1]['column_type'] = 'text'
    calendar = rows['aggregate-products'][-1]
    calendar.update(record_count=80, person_count=40, repeated=40, share_of_eligible='0.5')
    rows['aggregate-products'].append(dict(calendar, group_value=label))
    return rows


def calendar_split(year, module='annual'):
    rows = candidate(160)
    primary = availability(coverage([160], quality=160), 160)
    for table in (YEARS, 'atlas_date_quality_counts', 'atlas_coverage_status', 'measurement-operations'):
        rows[table] = primary[table]
    rows['field-evidence'][1]['column_type'] = 'date'
    rows['source-evidence'][0].update(years_released='2012', year_evidence='released_years', parse_result='valid 160')
    records = rows['aggregate-products'][-1]
    records['group_value'] = year
    if module == 'annual':
        rows['collection-outcomes'][-1].update(module=module, review='timing_unconfirmed')
        records['basis'] = 'source_records_and_distinct_people'
    return rows


def outcomes():
    for n, result in [(40, 'reject'), (80, 'ok'), (81, 'protect'), (84, 'protect'), (85, 'ok'), (160, 'ok')]:
        yield f'recorded {n}', recording(n), result
    for n, result in [(115, 'ok'), (116, 'protect'), (119, 'protect'), (120, 'ok'), (125, 'reject'), (160, 'reject')]:
        yield f'missing {n}', half_missing(n), result
    yield 'too many recorded', entire_scope(155), 'reject'
    yield 'exact fit', entire_scope(160), 'ok'
    for module in ('bmi', 'micro_result'):
        yield module + ' zero', diagnostic(0, module), 'reject'
        yield module + ' full', diagnostic(160, module), 'ok'
    yield 'recorded invalid', candidate_classes(80, 'invalid'), 'reject'
    yield 'calendar plus invalid', candidate_classes(160, 'invalid'), 'ok'
    yield 'calendar plus missing', candidate_classes(80, 'missing'), 'ok'
    yield 'equal partitions', calendar_split('2012'), 'ok'
    yield 'different partitions', calendar_split('2013'), 'reject'
    failed = empty('query_failed', 'failed')
    failed['source-evidence'][0]['years_released'] = '2012'
    yield 'impossible year', failed, 'reject'


class RecordingLimits(unittest.TestCase):
    def test_build_and_disclosure_decisions(self):
        for label, rows, expected in outcomes():
            for private in (True, False):
                with self.subTest(case=label, review=private), tempfile.TemporaryDirectory() as work:
                    args = sample(Path(work) / 'data', rows)
                    if expected == 'reject' or (not private and expected == 'protect'):
                        with self.assertRaises(ValueError):
                            build.build(**args, review_only=private)
                        self.assertFalse(args['output'].exists())
                    else:
                        pin = build.build(**args, review_only=private)
                        manifest = package.verify_tree(args['output'], pin=pin)
                        self.assertTrue(manifest['review_only'])
                        self.assertEqual(manifest['release_state'], 'held' if expected == 'protect'
                                         else 'review_only' if private else 'unresolved')

    def test_calendar_rule_matches_for_both_primary_and_annual_text(self):
        rows = calendar_split('2013')
        # Both selected-year producers invoke the same v1 year rule.
        rows['field-evidence'][1]['column_type'] = 'text'
        with self.assertRaisesRegex(ValueError, 'annual'):
            load(rows)

    def test_annual_requires_matching_noncalendar_classes(self):
        rows = calendar_split('2012')
        primary = coverage([80], quality=80)
        for table in (YEARS, 'atlas_date_quality_counts'):
            rows[table] = primary[table]
        rows['source-evidence'][0]['parse_result'] = 'valid 80, unrecognised 80'
        year = rows['aggregate-products'][-1]
        year.update(record_count=80, person_count=40, repeated=40, share_of_eligible='0.5')
        rows['aggregate-products'].append(dict(year, group_value='unrecognised'))
        load(rows)
        rows['aggregate-products'][-1]['group_value'] = 'sentinel'
        with self.assertRaisesRegex(ValueError, 'annual'):
            load(rows)

    def test_different_parser_can_disagree(self):
        load(calendar_split('2013', 'candidate_year'))

    def test_whitespace_is_not_a_proven_missing_value(self):
        rows = half_missing(160)
        rows['field-evidence'][0]['column_type'] = 'text'
        load(rows)

    def test_invalid_is_present_but_not_necessarily_usable(self):
        for value in ('outside_range', 'sentinel_candidate'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'exceed.*available'):
                load(candidate_classes(80, value))


if __name__ == '__main__':
    unittest.main()
