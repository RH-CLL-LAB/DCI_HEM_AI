"""Fictional boundary tests. Never infer people from record complements."""
import tempfile
import unittest
from pathlib import Path

from test_build import build, package, sample
from test_consistency import candidate, recording
from test_contract import Lookup, VERSION, decision_for, key_for, load
from test_coverage_integrity import availability, labels, STATUS, YEARS
from test_failed_coverage import empty
from test_interop import coverage
from screened import validate as validation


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


def visible_year(year, module='annual'):
    rows = calendar_split('2012', module)
    rows[STATUS][0]['release_status'] = 'partial_labels_counts_withheld'
    rows[YEARS] = [dict(labels(1)[YEARS][0], year=year)]
    rows['source-evidence'][0].update(years_released=year, year_evidence='labels_only_counts_withheld')
    return rows


ACCEPT = (('accept', 'unresolved'), ('accept', 'review_only'))
HOLD = (('reject', 'Disclosure review required before release'), ('held', 'held'))
OVER_CAPACITY = (('reject', 'Released missing records exceed field capacity'),) * 2
CONFLICT = (('reject', 'Conflicting annual calendar partitions'),) * 2


def capacity_cases():
    yield 'full identical', calendar_split('2012'), ACCEPT
    yield 'full different', calendar_split('2013'), CONFLICT
    yield 'partial phantom label', visible_year('2013'), CONFLICT
    yield 'partial different parser', visible_year('2013', 'candidate_year'), ACCEPT
    for kind, counts in [
            ('integer', [(120, ACCEPT), (160, OVER_CAPACITY), (119, HOLD)]),
            ('numeric', [(120, ACCEPT), (160, OVER_CAPACITY), (119, HOLD)]),
            ('double precision', [(160, OVER_CAPACITY)]),
            ('real', [(160, OVER_CAPACITY)]),
            ('text', [(160, ACCEPT)])]:
        for available, expected in counts:
            rows = half_missing(available)
            rows['field-evidence'][0]['column_type'] = kind
            yield f'{kind} available {available}', rows, expected


def build_decision(rows, review):
    with tempfile.TemporaryDirectory() as work:
        args = sample(Path(work) / 'data', rows)
        try:
            pin = build.build(**args, review_only=review)
        except ValueError as exc:
            if args['output'].exists():
                raise AssertionError('Rejected build left an output directory') from exc
            return 'reject', str(exc)
        manifest = package.verify_tree(args['output'], pin=pin)
        if manifest['review_only'] is not True:
            raise AssertionError('Fictional package unexpectedly granted release')
        state = manifest['release_state']
        return ('held' if state == 'held' else 'accept'), state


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
    def assert_decisions(self, label, rows, expected):
        for review, result in zip((False, True), expected):
            with self.subTest(case=label, review=review):
                self.assertEqual(build_decision(rows, review), result)

    def test_calendar_labels_and_missing_capacity_in_both_modes(self):
        cases = list(capacity_cases())
        self.assertEqual(len(cases), 13)
        self.assertEqual(len({case[0] for case in cases}), 13)
        for case in cases:
            self.assert_decisions(*case)

    def test_visible_label_support_cannot_exceed_released_annual_support(self):
        for support in (5, 20, 21, 41):
            rows = visible_year('2012')
            year = rows['aggregate-products'][-1]
            year.update(record_count=40, person_count=20, repeated=20, share_of_eligible='0.25')
            rows['aggregate-products'].append(dict(year, group_value='2013', record_count=120,
                person_count=60, repeated=60, share_of_eligible='0.75'))
            rows[YEARS][0]['support_k'] = support
            with self.subTest(support=support):
                if support <= 20:
                    load(rows)
                else:
                    with self.assertRaisesRegex(ValueError, 'annual support'):
                        load(rows)

    def test_untyped_partition_cannot_certify_comparability(self):
        for index, rows in [(0, half_missing(160)), (1, visible_year('2013'))]:
            rows['field-evidence'][index]['column_type'] = ''
            from screened.validate import recording_bounds
            self.assertIn('unresolved', recording_bounds(load(rows)).values())

    def test_numeric_thresholds_and_default_abstention(self):
        for kind in ('numeric', 'real', 'double precision'):
            for available, expected in [(120, ACCEPT), (116, HOLD), (115, ACCEPT), (114, ACCEPT)]:
                rows = half_missing(available)
                rows['field-evidence'][0]['column_type'] = kind
                self.assert_decisions((kind, available), rows, expected)
        # Twenty parsed and twenty invalid recordings use forty records.
        # The numeric row repeats the parsed group and consumes no extra rows.
        for available, expected in [(40, ACCEPT), (20, (('reject', 'Released records exceed available field rows'),) * 2)]:
            rows = half_missing(available)
            rows['field-evidence'][0]['column_type'] = 'numeric'
            products = rows['aggregate-products']
            products.extend(dict(products[0], group_value=label, record_count=20, person_count=10,
                                 repeated=10, share_of_eligible='0.125') for label in ('numeric', 'parsed', 'invalid'))
            self.assert_decisions(('mixed recordings', available), rows, expected)
        rows = half_missing(119)
        rows['field-evidence'][0]['column_type'] = 'numeric'
        tables = load(rows)
        self.assertEqual(decision_for(tables)['state'], 'held')
        with self.assertRaisesRegex(ValueError, 'Approval conflicts'):
            decision_for(tables, approved=True)
        table = 'aggregate-products'
        key = key_for(table, tables[table][-1])
        self.assertEqual(Lookup(tables).resolve(table, key, 'record_count', **VERSION)['decision'], 'abstain')

    def test_numeric_type_alone_cannot_establish_comparability(self):
        rows = half_missing(120)
        rows['field-evidence'][0]['column_type'] = 'numeric'
        tables = load(rows)
        field, job, population = (tables[table][0] for table in
                                  ('field-evidence', 'collection-outcomes', 'source-populations'))
        comparable = validation.recording_comparable
        self.assertTrue(comparable(field, job, population))
        for change in (dict(column_type='text'), dict(source_name='oak'), dict(column_name='Other'),
                       dict(run_id='other'), dict(record_scope='other'), dict(measurement_basis='people'),
                       dict(availability_privacy_status='not_profiled'), dict(n_rows='1000')):
            with self.subTest(change=change):
                self.assertFalse(comparable(dict(field, **change), job, population))
        for change in (dict(build_id='other'), dict(denominator='linked_only'), dict(state='failed'),
                       dict(basis='finite_encoding_only'), dict(module='encoding')):
            with self.subTest(change=change):
                self.assertFalse(comparable(field, dict(job, **change), population))
        for change in (dict(route='indirect'), dict(eligible='161'), dict(run_id='other'),
                       dict(table_name='oak'), dict(excluded='10')):
            with self.subTest(change=change):
                self.assertFalse(comparable(field, job, dict(population, **change)))
        linked_field = dict(field, key_status='direct_linked_only_aggregate_counts_only')
        linked_job = dict(job, denominator='linked_only')
        subset = dict(population, denominator='linked_only', eligible='120', excluded='40')
        self.assertTrue(comparable(linked_field, linked_job, subset))
        self.assertFalse(comparable(linked_field, job, subset))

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
